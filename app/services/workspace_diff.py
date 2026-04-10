git branch -M main"""
Ground-truth file changes: git when available, else snapshot-before vs snapshot-after.
"""

from __future__ import annotations

import difflib
import os
import subprocess
import uuid
from pathlib import Path
from typing import Optional

# snapshot_id -> (resolved root, path -> text content)
_SNAPSHOTS: dict[str, tuple[Path, dict[str, str]]] = {}

_DEFAULT_IGNORE_DIRS = frozenset(
    {
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        "dist",
        "build",
        ".idea",
        ".mypy_cache",
        ".pytest_cache",
        "target",
        ".cache",
    }
)

_MAX_FILE_BYTES = 512_000
_MAX_FILES = 8000


def is_git_repo(root: Path) -> bool:
    return (root.resolve() / ".git").exists()


def git_diff_and_status(root: Path) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Returns (diff_unified, status_short, error)."""
    r = Path(root).resolve()
    if not is_git_repo(r):
        return None, None, None
    try:
        d = subprocess.run(
            ["git", "-C", str(r), "diff", "HEAD"],
            capture_output=True,
            text=True,
        )
        st = subprocess.run(
            ["git", "-C", str(r), "status", "--short"],
            capture_output=True,
            text=True,
        )
        err = (d.stderr or st.stderr or "").strip() or None
        return d.stdout or "", st.stdout or "", err
    except Exception as e:
        return None, None, str(e)


def _should_skip_dir(name: str) -> bool:
    return name in _DEFAULT_IGNORE_DIRS


def snapshot_text_files(root: Path) -> dict[str, str]:
    root = root.resolve()
    out: dict[str, str] = {}
    count = 0
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        dirnames[:] = [d for d in dirnames if not _should_skip_dir(d)]
        for fn in filenames:
            if count >= _MAX_FILES:
                return out
            path = Path(dirpath) / fn
            rel = str(path.relative_to(root))
            try:
                st = path.stat()
                if st.st_size > _MAX_FILE_BYTES:
                    continue
                raw = path.read_bytes()
                if b"\0" in raw[:4096]:
                    continue
                text = raw.decode("utf-8", errors="replace")
            except OSError:
                continue
            out[rel] = text
            count += 1
    return out


def create_snapshot(root: str) -> tuple[str, int]:
    r = Path(root).expanduser().resolve()
    if not r.is_dir():
        raise ValueError(f"not a directory: {r}")
    data = snapshot_text_files(r)
    sid = str(uuid.uuid4())
    _SNAPSHOTS[sid] = (r, data)
    return sid, len(data)


def diff_snapshot_to_now(snapshot_id: str) -> tuple[Path, dict[str, object]]:
    if snapshot_id not in _SNAPSHOTS:
        raise KeyError("unknown snapshot_id")
    root, before = _SNAPSHOTS[snapshot_id]
    if not root.is_dir():
        raise ValueError(f"root no longer exists: {root}")
    after = snapshot_text_files(root)

    created: list[str] = []
    deleted: list[str] = []
    modified: list[dict[str, str]] = []

    for p in after:
        if p not in before:
            created.append(p)
        elif before[p] != after[p]:
            u = "\n".join(
                difflib.unified_diff(
                    before[p].splitlines(),
                    after[p].splitlines(),
                    fromfile=f"a/{p}",
                    tofile=f"b/{p}",
                    lineterm="",
                )
            )
            modified.append({"path": p, "unified_diff": u})

    for p in before:
        if p not in after:
            deleted.append(p)

    return root, {
        "created": created,
        "deleted": deleted,
        "modified": modified,
    }


def delete_snapshot(snapshot_id: str) -> None:
    _SNAPSHOTS.pop(snapshot_id, None)


def get_snapshot_root(snapshot_id: str) -> Path:
    if snapshot_id not in _SNAPSHOTS:
        raise KeyError("unknown snapshot_id")
    return _SNAPSHOTS[snapshot_id][0]


def get_snapshot_files(snapshot_id: str) -> dict[str, str]:
    if snapshot_id not in _SNAPSHOTS:
        raise KeyError("unknown snapshot_id")
    return dict(_SNAPSHOTS[snapshot_id][1])
