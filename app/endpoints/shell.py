from fastapi import APIRouter, Depends

from app.controllers.shell_controller import ShellController, get_shell_controller
from app.models.command import CommandResult, ExecuteRequest
from app.models.session import SessionResetResponse, SessionStateResponse

router = APIRouter(tags=["shell"])


@router.get("/state", response_model=SessionStateResponse)
def state(controller: ShellController = Depends(get_shell_controller)) -> SessionStateResponse:
    return controller.get_state()


@router.post("/execute", response_model=CommandResult)
def execute(
    body: ExecuteRequest,
    controller: ShellController = Depends(get_shell_controller),
) -> CommandResult:
    return controller.execute(body)


@router.post("/session/reset", response_model=SessionResetResponse)
def reset_session(
    controller: ShellController = Depends(get_shell_controller),
) -> SessionResetResponse:
    return controller.reset()
