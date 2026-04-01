from __future__ import annotations

import re
from dataclasses import dataclass

import httpx


@dataclass
class GitHubPRFile:
    filename: str
    status: str
    additions: int
    deletions: int
    changes: int
    patch: str | None


_GITHUB_RE = re.compile(r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")
_GITHUB_ANY_RE = re.compile(r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)(?:/.*)?$")
_PR_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/pull/(?P<number>\d+)(?:/.*)?$"
)


def parse_repo_url(repo_url: str) -> tuple[str, str] | None:
    match = _GITHUB_RE.match(repo_url.strip())
    if not match:
        return None
    owner = match.group("owner")
    repo = match.group("repo")
    return owner, repo


def extract_owner_repo(repo_url: str) -> tuple[str, str] | None:
    match = _GITHUB_ANY_RE.match(repo_url.strip())
    if not match:
        return None
    owner = match.group("owner")
    repo = match.group("repo").removesuffix(".git")
    return owner, repo


def parse_pr_url(pr_url: str) -> tuple[str, str, int] | None:
    match = _PR_RE.match(pr_url.strip())
    if not match:
        return None
    owner = match.group("owner")
    repo = match.group("repo")
    number = int(match.group("number"))
    return owner, repo, number


async def list_pr_files(owner: str, repo: str, pr_number: int, github_token: str | None) -> list[GitHubPRFile]:
    url = f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/files"
    headers = {"Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    files: list[GitHubPRFile] = []
    page = 1
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            response = await client.get(url, headers=headers, params={"per_page": 100, "page": page})
            response.raise_for_status()
            data = response.json()
            if not data:
                break
            for item in data:
                files.append(
                    GitHubPRFile(
                        filename=item.get("filename", ""),
                        status=item.get("status", ""),
                        additions=int(item.get("additions", 0)),
                        deletions=int(item.get("deletions", 0)),
                        changes=int(item.get("changes", 0)),
                        patch=item.get("patch"),
                    )
                )
            page += 1
    return files
