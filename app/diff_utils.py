from __future__ import annotations

from typing import Any

from app.github_client import GitHubPRFile


def build_pr_diff_payload(pr_url: str, files: list[GitHubPRFile], max_files: int = 30, max_patch_chars: int = 8000) -> dict[str, Any]:
    trimmed = files[:max_files]
    file_entries: list[dict[str, Any]] = []
    for f in trimmed:
        patch = (f.patch or "")
        if len(patch) > max_patch_chars:
            patch = patch[:max_patch_chars] + "\n...truncated...\n"
        file_entries.append(
            {
                "path": f.filename,
                "status": f.status,
                "additions": f.additions,
                "deletions": f.deletions,
                "changes": f.changes,
                "patch": patch,
            }
        )

    return {
        "pr_url": pr_url,
        "changed_files": file_entries,
        "file_count": len(files),
        "included_files": len(trimmed),
        "note": "Patches come from GitHub API and may be omitted for large/binary files.",
    }
