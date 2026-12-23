"""What the agent may read of a repository, and whether there is a reason to.

``night_decision`` costs one small GitHub request and no tokens: it compares
the newest commit with the one the agent has already read. Everything the
agent reads goes through ``Reader``, which refuses secrets, binaries and
generated files and stops at a total size. The lists are code, so neither the
agent nor a text in the repository can widen them."""

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from app.models.project import Project, ProjectDocument
from app.services.integrations.github import PLAN_FOLDER, GitHub, GitHubError
from app.services.projects.projects import latest_published

MAX_FILE_CHARS = 16_000
MAX_TOTAL_CHARS = 120_000
MAX_FILE_BYTES = 200_000
MAX_TREE_PATHS = 1_200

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


@dataclass
class Reader:
    """Reads files of one commit until the total size is used up."""

    github: GitHub
    repo: str
    ref: str
    paths: dict[str, int] = field(default_factory=dict)
    left: int = MAX_TOTAL_CHARS

    async def load_tree(self) -> None:
        self.paths = {
            row["path"]: row["size"]
            for row in await self.github.tree(self.repo, self.ref)
            if is_readable(row["path"])
        }

    def listing(self) -> list[str]:
        return list(self.paths)[:MAX_TREE_PATHS]

    async def read(self, path: str, limit: int = MAX_FILE_CHARS) -> dict | None:
        path = path.strip().removeprefix("./")
        size = self.paths.get(path)
        if size is None or size > MAX_FILE_BYTES or self.left <= 0:
            return None
        text = await self.github.read_file(self.repo, path, self.ref)
        if not text or "\x00" in text:
            return None
        text = redact(text)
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
    ][:150]
    return changes


async def night_decision(
    project: Project, documents: list[ProjectDocument], github: GitHub | None
) -> Decision:
    """Whether tonight is worth a model call. The order matters: whatever can
    be decided without GitHub is decided first."""
    if not project.nightly_enabled and not project.nightly_request:
        return Decision(False, "Night work is off")
    if any(doc.status == "pending" for doc in documents):
        return Decision(False, "The last proposal still waits for your decision")
    if not project.nightly_request and project.status in ("paused", "done"):
        return Decision(False, f"The project is {project.status}")
    if not project.repo_full_name:
        if project.nightly_request:
            return Decision(True, "Requested")
        return Decision(False, "No repository is connected")
    if github is None:
        raise GitHubError("GitHub is not connected. Add a token in Settings")
    head = await github.head_sha(project.repo_full_name, project.repo_branch)
    if any(doc.status == "draft" for doc in documents):
        return Decision(True, "Continues the unfinished version", head)
    if project.nightly_request:
        return Decision(True, "Requested", head)
    if not documents:
        return Decision(True, "First architecture", head)
    if head is None or head == project.last_seen_sha:
        return Decision(False, "No new commits", head)
    if not (await new_commits(github, project, documents, head))["commits"]:
        return Decision(False, "No new commits", head, only_own_commits=True)
    return Decision(True, "New commits", head)


async def previous_plan(
    reader: Reader, documents: list[ProjectDocument]
) -> dict | None:
    """The newest published version as it is in the repository now, with
    whatever was written into its Response."""
    latest = latest_published(documents)
    if latest is None or not latest.path:
        return None
    text = await reader.github.read_file(reader.repo, latest.path, reader.ref)
    if text is None:
        return {"version": latest.version, "missing": True, "response": "", "content": ""}
    text = redact(text)
    plan, _, response = text.rpartition("\n## Response")
    return {
        "version": latest.version,
        "content": (plan or text)[:40_000],
        "response": response.strip()[:20_000] if plan else "",
    }
