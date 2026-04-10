"""Shared /run logic for HTTP POST and WebSocket."""

from __future__ import annotations

import asyncio
import functools
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from app.controllers.shell_controller import ShellController
from app.models.workspace import RunRequest, RunResponse
from app.services.cursor_control import dismiss_chat, send_prompt
from app.services.fs_quiescence import wait_for_quiescence
from app.services.workspace_diff import create_snapshot, get_snapshot_files
from app.services.workspace_inspect import compose_inspect

logger = logging.getLogger(__name__)


def resolve_run_root(raw: str | None, shell: ShellController) -> Path:
    if raw is None or not str(raw).strip():
        return shell.session_cwd.resolve()
    return Path(raw).expanduser().resolve()


async def execute_run_async(
    body: RunRequest,
    shell: ShellController,
    on_progress: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
) -> RunResponse:
    root = resolve_run_root(body.root, shell)
    if not root.is_dir():
        raise ValueError(
            f"root is not an existing directory: {root}. "
            "Omit root to use the shell session cwd, or pass a valid path.",
        )

    snapshot_id, files_captured = await asyncio.to_thread(create_snapshot, str(root))
    baseline = get_snapshot_files(snapshot_id)

    send_ok, send_detail = await asyncio.to_thread(
        functools.partial(send_prompt, body.prompt, retries=body.prompt_retries),
    )

    qstats = await wait_for_quiescence(
        root,
        baseline,
        interval_s=body.poll_interval_seconds,
        consecutive_quiet=body.consecutive_quiet_polls,
        require_change_from_baseline=body.require_change_from_baseline,
        on_tick=on_progress,
    )

    dismiss_ok, dismiss_detail = await asyncio.to_thread(dismiss_chat)
    if not dismiss_ok:
        logger.warning("dismiss_chat after quiescence failed: %s", dismiss_detail)

    changes = await asyncio.to_thread(compose_inspect, root, snapshot_id)

    return RunResponse(
        root=str(root),
        prompt=body.prompt,
        cursor_send_ok=send_ok,
        cursor_send_detail=send_detail or None,
        baseline_files_captured=files_captured,
        changes=changes,
        quiescence_polls=qstats["polls"],
        quiescence_seen_change_from_baseline=qstats["seen_change_from_baseline"],
    )
