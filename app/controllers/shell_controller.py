from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.controllers.shell_session import ShellSession
from app.models.command import CommandResult, ExecuteRequest
from app.models.session import SessionResetResponse, SessionStateResponse


class ShellController:
    def __init__(self, initial_cwd: Optional[Path] = None) -> None:
        self._session = ShellSession(initial_cwd=initial_cwd)

    @property
    def session_cwd(self) -> Path:
        """Stateful shell cwd (updated by `cd` via /execute); same logical pwd as GET /state."""
        return self._session.cwd

    def execute(self, body: ExecuteRequest) -> CommandResult:
        return self._session.execute(body.command)

    def get_state(self) -> SessionStateResponse:
        return SessionStateResponse(cwd=str(self._session.cwd))

    def reset(self) -> SessionResetResponse:
        self._session = ShellSession()
        return SessionResetResponse(cwd=str(self._session.cwd), reset=True)


_shell_controller = ShellController()


def get_shell_controller() -> ShellController:
    return _shell_controller
