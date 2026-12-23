"""The few GitHub calls the projects domain needs.

One rule lives here rather than with the callers: nothing is ever written
outside ``PLAN_FOLDER``. The path is checked before GitHub is asked."""

import base64
import re
from urllib.parse import quote

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.integrations import store
from app.services.integrations.store import IntegrationError

API_URL = "https://api.github.com"
API_VERSION = "2026-03-10"
PLAN_FOLDER = "docs/lifeos"
_PLAN_PATH = re.compile(rf"^{PLAN_FOLDER}/v\d{{3,}}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$")

JSON_TYPE = "application/vnd.github+json"
RAW_TYPE = "application/vnd.github.raw+json"
SHA_TYPE = "application/vnd.github.sha"


class GitHubError(IntegrationError):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

    @property
    def is_token_problem(self) -> bool:
        return self.status == 401


def check_plan_path(path: str) -> str:
    if not _PLAN_PATH.fullmatch(path):
        raise GitHubError(f"Life OS writes only into {PLAN_FOLDER}/, not '{path}'")
    return path


def _explain(response: httpx.Response) -> str:
    code = response.status_code
    try:
        said = str(response.json().get("message") or "")
    except (ValueError, AttributeError):
        said = ""
    if code == 401:
        return "GitHub rejected the token. It may have expired; add a new one in Settings"
    if code == 403 and response.headers.get("x-ratelimit-remaining") == "0":
        return "The GitHub request limit is used up. Try again later"
    if code == 403:
        return f"The GitHub token is not allowed to do this. {said}".strip()
    if code == 404:
        return "GitHub did not find it, or the token has no access to this repository"
    if code == 409:
        return f"GitHub reported a conflict. {said}".strip()
    if code == 422:
        return f"GitHub refused the change. {said}".strip()
    return f"GitHub answered with HTTP {code}. {said}".strip()


class GitHub:
    def __init__(self, token: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(
            base_url=API_URL,
            timeout=20.0,
            follow_redirects=True,
            transport=transport,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": JSON_TYPE,
                "X-GitHub-Api-Version": API_VERSION,
            },
        )

    async def __aenter__(self) -> "GitHub":
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self._client.aclose()

    async def _send(self, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            response = await self._client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise GitHubError("Could not reach GitHub") from exc
        if response.is_error:
            raise GitHubError(_explain(response), response.status_code)
        return response

    async def repositories(self) -> list[dict]:
        """Personal repositories the token can see, never an organisation's."""
        found: list[dict] = []
        for page in range(1, 6):
            rows = (
                await self._send(
                    "GET",
                    "/user/repos",
                    params={
                        "affiliation": "owner",
                        "sort": "pushed",
                        "per_page": 100,
                        "page": page,
                    },
                )
            ).json()
            found += [
                {
                    "full_name": row["full_name"],
                    "default_branch": row.get("default_branch") or "main",
                    "private": bool(row.get("private")),
                    "description": row.get("description") or "",
                    "language": row.get("language"),
                    "pushed_at": row.get("pushed_at"),
                }
                for row in rows
                if (row.get("owner") or {}).get("type") == "User"
            ]
            if len(rows) < 100:
                break
        return found

    async def repository(self, repo: str) -> dict:
        row = (await self._send("GET", f"/repos/{repo}")).json()
        if (row.get("owner") or {}).get("type") != "User":
            raise GitHubError("Only personal repositories can be connected")
        return {
            "full_name": row["full_name"],
            "default_branch": row.get("default_branch") or "main",
            "private": bool(row.get("private")),
        }

    async def head_sha(self, repo: str, branch: str) -> str | None:
        """The newest commit of the branch; None while the repository is empty."""
        try:
            response = await self._send(
                "GET",
                f"/repos/{repo}/commits/{quote(f'heads/{branch}')}",
                headers={"Accept": SHA_TYPE},
            )
        except GitHubError as exc:
            if exc.status == 409:
                return None
            raise
        return response.text.strip() or None

    async def compare(self, repo: str, base: str, head: str) -> dict:
        data = (await self._send("GET", f"/repos/{repo}/compare/{base}...{head}")).json()
        return {
            "commits": [_commit(row) for row in data.get("commits") or []],
            "files": [
                {
                    "path": row["filename"],
                    "status": row.get("status"),
                    "additions": row.get("additions"),
                    "deletions": row.get("deletions"),
                }
                for row in data.get("files") or []
            ],
        }

    async def commits(
        self, repo: str, ref: str, *, path: str | None = None, limit: int = 30
    ) -> list[dict]:
        params: dict = {"sha": ref, "per_page": limit}
        if path:
            params["path"] = path
        rows = (await self._send("GET", f"/repos/{repo}/commits", params=params)).json()
        return [_commit(row) for row in rows]

    async def tree(self, repo: str, sha: str) -> list[dict]:
        data = (
            await self._send(
                "GET", f"/repos/{repo}/git/trees/{sha}", params={"recursive": "1"}
            )
        ).json()
        return [
            {"path": row["path"], "size": row.get("size") or 0}
            for row in data.get("tree") or []
            if row.get("type") == "blob"
        ]

    async def read_file(self, repo: str, path: str, ref: str | None = None) -> str | None:
        """The text of a file; None when it does not exist or is not text."""
        try:
            response = await self._send(
                "GET",
                f"/repos/{repo}/contents/{quote(path)}",
                params={"ref": ref} if ref else None,
                headers={"Accept": RAW_TYPE},
            )
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        try:
            return response.content.decode("utf-8")
        except UnicodeDecodeError:
            return None

    async def plan_files(self, repo: str, branch: str | None) -> list[str]:
        """Names of the plans already in the repository."""
        try:
            rows = (
                await self._send(
                    "GET",
                    f"/repos/{repo}/contents/{PLAN_FOLDER}",
                    params={"ref": branch} if branch else None,
                )
            ).json()
        except GitHubError as exc:
            if exc.status == 404:
                return []
            raise
        return [row["name"] for row in rows if isinstance(row, dict) and row.get("name")]

    async def read_plan(self, repo: str, path: str, branch: str) -> tuple[str, str] | None:
        """The text of a plan and the sha of exactly that text."""
        check_plan_path(path)
        try:
            row = (
                await self._send(
                    "GET", f"/repos/{repo}/contents/{quote(path)}", params={"ref": branch}
                )
            ).json()
        except GitHubError as exc:
            if exc.status == 404:
                return None
            raise
        return base64.b64decode(row["content"]).decode("utf-8"), row["sha"]

    async def update_plan(
        self, repo: str, path: str, content: str, message: str, branch: str, sha: str
    ) -> str:
        """Changes a plan and returns the commit. GitHub refuses it when the
        file is no longer the one with this sha, so nobody's edit is lost."""
        check_plan_path(path)
        body = {
            "message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
            "branch": branch,
            "sha": sha,
        }
        data = (await self._send("PUT", f"/repos/{repo}/contents/{quote(path)}", json=body)).json()
        return data["commit"]["sha"]

    async def create_plan(
        self, repo: str, path: str, content: str, message: str, branch: str | None
    ) -> str:
        """Adds one new plan file and returns the commit. GitHub refuses an
        existing file without its sha, so nothing can be overwritten."""
        check_plan_path(path)
        body: dict = {
            "message": message,
            "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        }
        if branch:
            body["branch"] = branch
        data = (await self._send("PUT", f"/repos/{repo}/contents/{quote(path)}", json=body)).json()
        return data["commit"]["sha"]


def _commit(row: dict) -> dict:
    commit = row.get("commit") or {}
    return {
        "sha": row["sha"],
        "message": str(commit.get("message") or "")[:500],
        "date": (commit.get("committer") or {}).get("date"),
    }


async def connect(session: AsyncSession) -> GitHub:
    token = await store.get_secret(session, "github")
    if token is None:
        raise GitHubError("GitHub is not connected. Add a token in Settings")
    return GitHub(token)
