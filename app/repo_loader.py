from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from git import Repo

from app.config import Settings
from app.models import RepositorySnapshot

TEXT_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".java",
    ".go",
    ".rs",
    ".cpp",
    ".c",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".kt",
    ".md",
    ".yml",
    ".yaml",
    ".json",
    ".toml",
    ".env",
}

IGNORE_DIRS = {
    ".git",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".next",
    ".venv",
    "coverage",
}


def clone_repository(repo_url: str, branch: str | None, settings: Settings) -> Path:
    repo_id = uuid.uuid4().hex[:8]
    target_dir = settings.temp_dir / repo_id
    clone_url = repo_url
    if settings.github_token and repo_url.startswith("https://github.com/"):
        clone_url = repo_url.replace("https://", f"https://{settings.github_token}@", 1)
    Repo.clone_from(clone_url, target_dir, branch=branch, depth=1)
    return target_dir


def cleanup_repository(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def build_snapshot(
    repo_url: str,
    local_path: Path,
    branch: str,
    settings: Settings,
) -> RepositorySnapshot:
    file_summaries: list[dict[str, str]] = []
    selected_files: list[str] = []
    all_files: list[Path] = []

    for path in local_path.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORE_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_EXTENSIONS and path.name not in {"Dockerfile", "Makefile"}:
            continue
        all_files.append(path)

    prioritized = sorted(
        all_files,
        key=lambda p: (
            0
            if p.name.lower()
            in {"readme.md", "package.json", "requirements.txt", "requirements-dev.txt", "dockerfile"}
            else 1,
            len(p.parts),
            p.name.lower(),
        ),
    )

    for path in prioritized[: settings.max_files]:
        relative_path = path.relative_to(local_path).as_posix()
        content = path.read_text(encoding="utf-8", errors="ignore")[: settings.max_file_bytes]
        preview = "\n".join(content.splitlines()[:80])
        selected_files.append(relative_path)
        file_summaries.append(
            {
                "path": relative_path,
                "preview": preview,
                "bytes": str(path.stat().st_size),
            }
        )

    repo_name = repo_url.rstrip("/").split("/")[-1].removesuffix(".git") or local_path.name

    return RepositorySnapshot(
        repo_name=repo_name,
        repo_url=repo_url,
        branch=branch,
        local_path=str(local_path),
        total_files=len(all_files),
        selected_files=selected_files,
        file_summaries=file_summaries,
    )
