"""What the agent may read of a repository, and whether there is a reason to.

``night_decision`` costs one small GitHub request and no tokens: it compares
the newest commit with the one the agent has already read. Everything the
agent reads goes through ``Reader``, which refuses secrets, binaries and
generated files and stops at a total size. The lists are code, so neither the
agent nor a text in the repository can widen them."""

import fnmatch
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.models.goal import Goal
from app.models.project import Project, ProjectDocument
from app.services.integrations.github import PLAN_FOLDER, GitHub, GitHubError
from app.services.projects.plans import is_filled
from app.services.projects.projects import latest_published

MAX_FILE_CHARS = 16_000
MAX_TOTAL_CHARS = 120_000
MAX_FILE_BYTES = 200_000
MAX_TREE_PATHS = 1_200
# A repository with only texts: a long one is read by its sections.
MAX_DOCUMENT_BYTES = 3_000_000
MAX_SPLIT_DOCUMENTS = 10
MAX_CHANGED_CHARS = 30_000
MAX_PLAN_CHARS = 90_000
MAX_RESPONSE_CHARS = 60_000
DOCUMENT_SUFFIXES = frozenset({"", ".md", ".mdx", ".txt", ".rst", ".adoc"})

FORBIDDEN_NAMES = (
    ".env*", "*.env", "*.pem", "*.key", "*.pfx", "*.p12", "*.crt", "*.cer", "*.der",
    "*.jks", "*.keystore", "*.kdbx", "*.ppk", "id_rsa*", "id_ed25519*", "id_ecdsa*",
    ".npmrc", ".pypirc", ".netrc", ".htpasswd", "*secret*", "*credential*",
    "*password*", "appsettings.*.json", "local.settings.json", "service-account*.json",
    "*.sql", "*.dump", "*.bak", "*.sqlite", "*.sqlite3", "*.db", "*.mdf", "*.csv",
    "*.xlsx", "*.parquet", "*.tfstate*", "*.tfvars",
    "*.lock", "package-lock.json", "pnpm-lock.yaml", "*.min.js", "*.min.css", "*.map",
    "*.designer.cs", "*.g.cs", "*.snap",
    "*.png", "*.jpg", "*.jpeg", "*.gif", "*.webp", "*.ico", "*.svg", "*.pdf", "*.zip",
    "*.gz", "*.7z", "*.rar", "*.exe", "*.dll", "*.so", "*.jar", "*.nupkg", "*.woff*",
    "*.ttf", "*.mp3", "*.mp4", "*.wasm", "*.bin",
)
# These are read even though a pattern above matches them.
ALLOWED_NAMES = (".env.example", ".env.sample", ".env.template")
FORBIDDEN_FOLDERS = frozenset(
    {
        ".git", "node_modules", "bin", "obj", "dist", "build", "out", "vendor", "venv",
        ".venv", "__pycache__", ".next", ".angular", "coverage", "target", "packages",
        ".vs", ".idea", "secrets", ".ssh", ".aws",
    }
)
_SECRET_VALUE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\b(?:ghp|gho|ghs|github_pat|xox[abp]|AKIA|AIza|sk|tvly)[-_A-Za-z0-9]{16,}"
    r"|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}"
    r"|(?<=://)[^\s:/@]+:[^\s@/]+(?=@)",
    re.DOTALL,
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)((?:password|passwd|pwd|secret|api[_-]?key|token|connection[_-]?string)"
    r"[\"']?\s*[:=]\s*)([\"'])(?=[^\"'\n]{6,})[^\"'\n]+\2"
)


def is_readable(path: str) -> bool:
    parts = PurePosixPath(path)
    if ".." in parts.parts or path.startswith("/"):
        return False
    if any(folder.lower() in FORBIDDEN_FOLDERS for folder in parts.parts[:-1]):
        return False
    name = parts.name.lower()
    if name in ALLOWED_NAMES:
        return True
    return not any(fnmatch.fnmatchcase(name, pattern) for pattern in FORBIDDEN_NAMES)


def redact(text: str) -> str:
    """A key that was committed by mistake still never reaches a model."""
    text = _SECRET_VALUE.sub("[REDACTED]", text)
    return _SECRET_ASSIGNMENT.sub(r"\1\2[REDACTED]\2", text)


def split_text(path: str, text: str) -> dict[str, str]:
    """A long text by its headings, as ``path#3 Heading``. A section that is
    still too long is cut into parts, so nothing of it is left out."""
    sections: list[list[str]] = [["Beginning", ""]]
    fence = ""
    for line in text.splitlines(keepends=True):
        marker = re.match(r"\s*(`{3,}|~{3,})", line)
        if marker and not fence:
            fence = marker.group(1)
        elif marker and marker.group(1).startswith(fence):
            fence = ""
        elif not fence and (heading := re.match(r"#{1,3}\s+(.+)", line)):
            sections.append([heading.group(1).strip()[:120], ""])
        sections[-1][1] += line
    parts = [
        (title, body[start : start + MAX_FILE_CHARS])
        for title, body in sections
        if body.strip()
        for start in range(0, len(body), MAX_FILE_CHARS)
    ]
    return {f"{path}#{n} {title}": body for n, (title, body) in enumerate(parts, 1)}


@dataclass
class Reader:
    """Reads files of one commit until the total size is used up. When there
    are only texts, a long one is listed and read by its sections."""

    github: GitHub
    repo: str
    ref: str
    paths: dict[str, int] = field(default_factory=dict)
    left: int = MAX_TOTAL_CHARS
    done: set[str] = field(default_factory=set)
    sections: dict[str, str] = field(default_factory=dict)
    stage: str = "idea"

    async def load_tree(self) -> None:
        self.paths = {
            row["path"]: row["size"]
            for row in await self.github.tree(self.repo, self.ref)
            if is_readable(row["path"])
        }
        self.stage = _stage(self.paths)
        if self.stage != "documents":
            return
        long = [
            path
            for path, size in self.paths.items()
            if MAX_FILE_CHARS < size <= MAX_DOCUMENT_BYTES and not _is_plan(path)
        ]
        for path in long[:MAX_SPLIT_DOCUMENTS]:
            text = await self.github.read_file(self.repo, path, self.ref)
            if not text or "\x00" in text:
                continue
            sections = split_text(path, redact(text))
            del self.paths[path]
            self.sections |= sections
            self.paths |= {name: len(body) for name, body in sections.items()}

    async def changed_text(self, since: str | None, files: list[dict]) -> list[dict]:
        """What is new in the texts since a commit. A commit names only the
        file, which says nothing when the file is the whole project."""
        if self.stage != "documents" or since is None:
            return []
        changed: list[dict] = []
        left = MAX_CHANGED_CHARS
        names = [row["path"] for row in files if not _is_plan(row["path"])]
        for path in names[:MAX_SPLIT_DOCUMENTS]:
            new = await self.github.read_file(self.repo, path, self.ref)
            if not new or "\x00" in new:
                continue
            old = redact(await self.github.read_file(self.repo, path, since) or "")
            for name, body in split_text(path, redact(new)).items():
                if left > 0 and body.strip() not in old:
                    known = name if name in self.sections else path
                    changed.append({"path": known, "text": body[:left]})
                    left -= len(body)
        return changed

    def choose(self, asked: list[str], changed: list[dict]) -> list[str]:
        """What to read, most important first. Texts are read whole when they
        fit; otherwise what changed and what the agent asked for."""
        if self.stage != "documents":
            return asked
        rest = [path for path in self.paths if not _is_plan(path)]
        fits = sum(self.paths[path] for path in rest) <= self.left
        return [row["path"] for row in changed] + asked + (rest if fits else [])

    def most(self, count: int) -> int:
        """How many files at once; sections are small, the total size decides."""
        return MAX_TREE_PATHS if self.stage == "documents" else count

    def listing(self) -> list[str]:
        return list(self.paths)[:MAX_TREE_PATHS]

    async def read(self, path: str, limit: int = MAX_FILE_CHARS) -> dict | None:
        """None when the file may not be read, or was read already."""
        path = path.strip().removeprefix("./")
        if path in self.done:
            return None
        size = self.paths.get(path)
        if size is None or size > MAX_FILE_BYTES or self.left <= 0:
            return None
        text = self.sections.get(path)
        if text is None:
            text = redact(await self.github.read_file(self.repo, path, self.ref) or "")
        if not text or "\x00" in text:
            return None
        self.done.add(path)
        cut = min(limit, self.left)
        self.left -= min(len(text), cut)
        return {"path": path, "content": text[:cut], "cut": len(text) > cut}

    async def read_many(self, paths: list[str], count: int) -> list[dict]:
        files = []
        for path in dict.fromkeys(paths):
            if len(files) >= count:
                break
            file = await self.read(path)
            if file:
                files.append(file)
        return files


@dataclass(frozen=True)
class Decision:
    work: bool
    reason: str
    # The newest commit, or the idea's mark when there is no repository.
    head_sha: str | None = None
    # Everything new was written by Life OS, so it counts as read.
    only_own_commits: bool = False


async def new_commits(
    github: GitHub, project: Project, documents: list[ProjectDocument], head: str
) -> dict:
    """Commits and files since the last read, without Life OS's own."""
    own = {doc.commit_sha for doc in documents if doc.commit_sha}
    changes: dict | None = None
    if project.last_seen_sha:
        try:
            changes = await github.compare(project.repo_full_name, project.last_seen_sha, head)
        except GitHubError as exc:
            if exc.status != 404:
                raise
            # The history was rewritten; the last commits have to do.
    if changes is None:
        changes = {"commits": await github.commits(project.repo_full_name, head), "files": []}
    changes["commits"] = [row for row in changes["commits"] if row["sha"] not in own]
    changes["files"] = [
        row
        for row in changes["files"]
        if is_readable(row["path"]) or row["path"].startswith(f"{PLAN_FOLDER}/")
    ]
    # The plan with its response comes first, so a long list never cuts it off.
    changes["files"].sort(key=lambda row: not row["path"].startswith(f"{PLAN_FOLDER}/"))
    del changes["files"][150:]
    return changes


def idea_mark(project: Project, goal: Goal | None, documents: list[ProjectDocument]) -> str:
    """Stands in for a commit when there is no repository: it changes when
    the user changes the idea or answers a version. An accepted version alone
    changes nothing, so it does not order the next one."""
    said = [
        project.title,
        project.description,
        str(project.target_date or ""),
        # 50 and 50.00 are the same budget.
        f"{project.budget_bam:.2f}" if project.budget_bam is not None else "",
        [goal.title, goal.text, str(goal.target_date or "")] if goal else None,
        [doc.response_md for doc in documents if doc.response_md],
    ]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False).encode()).hexdigest()


def answered_here(project: Project, documents: list[ProjectDocument]) -> bool:
    """Whether the last version is kept in our table and was answered since the
    agent last looked. No commit says so, also when the project has got a
    repository in the meantime."""
    latest = latest_published(documents)
    if latest is None or latest.path or not is_filled(latest.response_md or ""):
        return False
    return project.last_checked_at is None or latest.updated_at > project.last_checked_at


def _is_plan(path: str) -> bool:
    return path.startswith(f"{PLAN_FOLDER}/")


def _stage(paths: dict[str, int]) -> str:
    """How much there is to build on: ``idea`` (no files), ``documents``
    (only texts, a research phase) or ``code``."""
    if not paths:
        return "idea"
    if all(
        PurePosixPath(path).suffix.lower() in DOCUMENT_SUFFIXES or _is_plan(path)
        for path in paths
    ):
        return "documents"
    return "code"


def stage(reader: Reader | None) -> str:
    return reader.stage if reader is not None else "idea"


async def night_decision(
    project: Project,
    documents: list[ProjectDocument],
    github: GitHub | None,
    goal: Goal | None = None,
) -> Decision:
    """Whether tonight is worth a model call. The order matters: whatever can
    be decided without GitHub is decided first."""
    if not project.nightly_enabled:
        return Decision(False, "Night work is off")
    waits = "The last proposal still waits for your decision"
    draft = next((doc for doc in documents if doc.status == "draft"), None)
    pending = next((doc for doc in documents if doc.status == "pending"), None)
    if pending is not None:
        # New work replaces a waiting version with a fresher one. Not when it
        # corrects an existing file, and not when the unfinished version was
        # started before it: the user asked for the waiting one later.
        replaces = (draft.outline or {}).get("replaces") if draft else str(pending.id)
        if (pending.outline or {}).get("revises") or replaces != str(pending.id):
            return Decision(False, waits)
    if project.status in ("paused", "done"):
        return Decision(False, f"The project is {project.status}")
    if not project.repo_full_name:
        mark = idea_mark(project, goal, documents)
        if draft is not None:
            return Decision(True, "Continues the unfinished version", mark)
        if mark == project.last_seen_sha:
            return Decision(False, waits if pending else "Nothing new about this idea", mark)
        return Decision(True, "The idea or its response changed", mark)
    if github is None:
        raise GitHubError("GitHub is not connected. Add a token in Settings")
    head = await github.head_sha(project.repo_full_name, project.repo_branch)
    if draft is not None:
        return Decision(True, "Continues the unfinished version", head)
    if not documents:
        return Decision(True, "First architecture", head)
    if answered_here(project, documents):
        return Decision(True, "A new response", head)
    if head is None or head == project.last_seen_sha:
        return Decision(False, waits if pending else "No new commits", head)
    if not (await new_commits(github, project, documents, head))["commits"]:
        return Decision(
            False, waits if pending else "No new commits", head, only_own_commits=True
        )
    return Decision(True, "New commits", head)


async def previous_plan(
    reader: Reader | None, documents: list[ProjectDocument]
) -> dict | None:
    """The newest published version as it is now, with whatever was written
    into its Response."""
    latest = latest_published(documents)
    if latest is None:
        return None
    if not latest.path:  # Written before there was a repository.
        return _plan(latest, redact(latest.content_md), redact(latest.response_md or ""))
    text = (
        await reader.github.read_file(reader.repo, latest.path, reader.ref) if reader else None
    )
    if text is None:
        return {"version": latest.version, "missing": True, "response": "", "content": ""}
    return _plan(latest, redact(text))


def _plan(latest: ProjectDocument, text: str, response: str | None = None) -> dict:
    plan, _, written = text.rpartition("\n## Response")
    if response is None:
        response = written if plan else ""
    return {
        "version": latest.version,
        "content": (plan or text)[:MAX_PLAN_CHARS],
        "response": response.strip()[:MAX_RESPONSE_CHARS],
    }
