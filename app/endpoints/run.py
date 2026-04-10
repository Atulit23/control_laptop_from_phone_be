import logging

from fastapi import APIRouter, Depends, HTTPException, WebSocket
from starlette.websockets import WebSocketDisconnect, WebSocketState

from app.controllers.shell_controller import ShellController, get_shell_controller
from app.models.workspace import RunRequest, RunResponse
from app.services.run_task import execute_run_async, resolve_run_root

logger = logging.getLogger(__name__)

router = APIRouter(tags=["run"])


async def _ws_send_json(websocket: WebSocket, data: dict) -> bool:
    """Send JSON; return False if the socket is already closed or disconnected."""
    try:
        await websocket.send_json(data)
        return True
    except (WebSocketDisconnect, RuntimeError, OSError) as e:
        logger.debug("ws send skipped: %s", e)
        return False


async def _ws_close(websocket: WebSocket) -> None:
    """Close only while still connected; avoids double-close RuntimeError."""
    try:
        if websocket.application_state == WebSocketState.CONNECTED:
            await websocket.close()
    except (RuntimeError, WebSocketDisconnect, OSError) as e:
        logger.debug("ws close skipped: %s", e)


@router.post("/run", response_model=RunResponse)
async def run_prompt(
    body: RunRequest,
    shell: ShellController = Depends(get_shell_controller),
) -> RunResponse:
    """
    Focus Cursor → send prompt → wait until filesystem is quiet (poll-based), then return diffs.
    For long runs, prefer WebSocket `/ws/run` to receive progress events.
    """
    try:
        return await execute_run_async(body, shell)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.websocket("/ws/run")
async def run_websocket(websocket: WebSocket) -> None:
    """
    Same as POST /run, but sends JSON messages:
    - `{"type":"started", "root": "...", "hint": "..."}` — sent right after your JSON is accepted (if you never see this, the connection died earlier, e.g. uvicorn --reload restarting).
    - `{"type":"progress", ...}` — quiescence ticks (first one is after the first poll interval).
      Includes `delta_from_baseline` (paths + counts vs the pre-prompt snapshot; baseline does not reset).
      `stable_count` is consecutive polls with no change since the *previous* poll. Full unified diffs are in `done.result.changes`.
    - `{"type":"done", "result": { ... RunResponse ... }}`
    - `{"type":"error", "detail": "..."}`
    """
    await websocket.accept()
    try:
        data = await websocket.receive_json()
        body = RunRequest.model_validate(data)
    except Exception as e:
        logger.warning("ws/run invalid body: %s", e)
        await _ws_send_json(websocket, {"type": "error", "detail": f"invalid body: {e}"})
        await _ws_close(websocket)
        return

    logger.info("ws/run start prompt=%r root=%s", body.prompt, body.root)
    shell = get_shell_controller()
    started_root = str(resolve_run_root(body.root, shell))
    await _ws_send_json(
        websocket,
        {
            "type": "started",
            "root": started_root,
            "hint": "If the socket drops with code 1012, avoid uvicorn --reload (file saves restart the worker). Use: uvicorn app.main:app --host 127.0.0.1 --port 8000",
        },
    )

    async def on_progress(ev: dict) -> None:
        await _ws_send_json(websocket, {"type": "progress", **ev})

    try:
        result = await execute_run_async(body, shell, on_progress=on_progress)
        await _ws_send_json(websocket, {"type": "done", "result": result.model_dump()})
        logger.info("ws/run done root=%s", result.root)
    except ValueError as e:
        logger.warning("ws/run error: %s", e)
        await _ws_send_json(websocket, {"type": "error", "detail": str(e)})
    except Exception as e:
        logger.exception("ws/run failed")
        await _ws_send_json(websocket, {"type": "error", "detail": str(e)})
    finally:
        await _ws_close(websocket)
