from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SnapshotDiffEntry(BaseModel):
    path: str
    unified_diff: str


class SnapshotDiffBundle(BaseModel):
    created: list[str] = Field(default_factory=list)
    deleted: list[str] = Field(default_factory=list)
    modified: list[SnapshotDiffEntry] = Field(default_factory=list)


class WorkspaceChanges(BaseModel):
    """Git + filesystem diff vs baseline snapshot."""

    has_git: bool
    git_diff: Optional[str] = None
    git_status_short: Optional[str] = None
    git_error: Optional[str] = None
    snapshot: Optional[SnapshotDiffBundle] = None


class RunRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "prompt": "write a python file to print hello world",
                    "poll_interval_seconds": 5,
                    "consecutive_quiet_polls": 5,
                    "prompt_retries": 3,
                }
            ]
        }
    )

    root: Optional[str] = Field(
        None,
        description="Project directory. Omit or null to use the shell session cwd (same as GET /state, updated by cd via /execute).",
        examples=["/home/atulitgaur/myproject"],
    )
    prompt: str = Field(..., min_length=1, description="Sent to Cursor chat (paste + Enter)")
    poll_interval_seconds: float = Field(
        5.0,
        ge=1.0,
        le=120.0,
        description="Seconds between filesystem snapshots while waiting for quiet disk",
    )
    consecutive_quiet_polls: int = Field(
        5,
        ge=1,
        le=50,
        description="Stop after this many polls in a row with no change since the previous poll",
    )
    require_change_from_baseline: bool = Field(
        False,
        description="If true, do not stop until at least one file differs from the pre-prompt snapshot",
    )
    prompt_retries: int = Field(3, ge=1, le=10)


class RunResponse(BaseModel):
    root: str
    prompt: str
    cursor_send_ok: bool
    cursor_send_detail: Optional[str] = None
    baseline_files_captured: int
    changes: WorkspaceChanges
    quiescence_polls: int = Field(
        ...,
        description="Poll intervals run before disk went quiet",
    )
    quiescence_seen_change_from_baseline: bool = Field(
        ...,
        description="Whether any file differed from the pre-prompt snapshot before stopping",
    )
