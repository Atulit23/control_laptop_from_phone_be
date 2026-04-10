"""Build WorkspaceChanges from disk + optional snapshot id (no FastAPI)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.models.workspace import (
    SnapshotDiffBundle,
    SnapshotDiffEntry,
    WorkspaceChanges,
)
from app.services.workspace_diff import (
    diff_snapshot_to_now,
    get_snapshot_root,
    git_diff_and_status,
    is_git_repo,
)


def compose_inspect(root: Path, snapshot_id: Optional[str]) -> WorkspaceChanges:
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("not a directory")

    has_git = is_git_repo(root)
    git_diff: str | None = None
    git_status: str | None = None
    git_error: str | None = None

    if has_git:
        git_diff, git_status, git_error = git_diff_and_status(root)

    snap_bundle: SnapshotDiffBundle | None = None
    if snapshot_id:
        base_root = get_snapshot_root(snapshot_id)
        if base_root.resolve() != root.resolve():
            raise ValueError("root must match the path used when creating this snapshot_id")
        _, raw = diff_snapshot_to_now(snapshot_id)
        modified = [
            SnapshotDiffEntry(path=m["path"], unified_diff=m["unified_diff"])
            for m in raw["modified"]  # type: ignore[index]
        ]
        snap_bundle = SnapshotDiffBundle(
            created=list(raw["created"]),  # type: ignore[arg-type]
            deleted=list(raw["deleted"]),  # type: ignore[arg-type]
            modified=modified,
        )

    if not has_git and not snapshot_id:
        raise ValueError(
            "No .git in this folder: create a baseline snapshot and pass snapshot_id.",
        )

    return WorkspaceChanges(
        has_git=has_git,
        git_diff=git_diff,
        git_status_short=git_status,
        git_error=git_error,
        snapshot=snap_bundle,
    )
