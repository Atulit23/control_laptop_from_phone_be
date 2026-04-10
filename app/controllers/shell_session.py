"""Stateful shell-like session: preserves cwd across commands."""

from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path
from typing import Any, Optional

from app.models.command import CommandResult
from app.utils.jarvis_parse import is_jarvis_command, parse_jarvis_stdout

# Default session cwd: user home (~). Using /home alone is not writable for normal users
# (only root can mkdir there); ~ is where mkdir/cd work without sudo.
_DEFAULT_BASE = Path.home()


def _subprocess_run_kwargs() -> dict[str, Any]:
    """
    Use bash for shell=True on POSIX so `source`, `[[`, etc. work (default /bin/sh is often dash).

    Override with env ``API_SHELL_EXECUTABLE`` (e.g. ``/bin/bash`` or ``/usr/bin/zsh``).
    """
    if os.name == "nt":
        return {}
    exe = os.environ.get("API_SHELL_EXECUTABLE", "/bin/bash").strip()
    if exe and Path(exe).is_file():
        return {"executable": exe}
    return {}


class ShellSession:
    """
    Tracks cwd (and previous cwd for `cd -`). Non-cd commands run via
    subprocess with shell=True in the current cwd.
    """

    def __init__(self, initial_cwd: Optional[Path] = None) -> None:
        self._cwd: Path = (initial_cwd or _DEFAULT_BASE).resolve()
        self._old_cwd: Optional[Path] = None
        os.environ["PWD"] = str(self._cwd)

    @property
    def cwd(self) -> Path:
        return self._cwd

    def _resolve_cd_target(self, arg: Optional[str]) -> Path:
        if arg is None or arg == "":
            return Path.home().resolve()
        if arg == "-":
            if self._old_cwd is None:
                raise ValueError("cd: OLDPWD not set")
            return self._old_cwd.resolve()
        p = Path(arg).expanduser()
        if not p.is_absolute():
            p = (self._cwd / p).resolve()
        else:
            p = p.resolve()
        return p

    def _handle_cd(self, command: str) -> CommandResult:
        parts = shlex.split(command)
        if not parts or parts[0] != "cd":
            raise AssertionError("not a cd command")

        if len(parts) == 1:
            target = self._resolve_cd_target(None)
        else:
            path_arg = parts[1]
            target = self._resolve_cd_target(path_arg)

        if not target.is_dir():
            return CommandResult(
                cwd=str(self._cwd),
                stderr=f"cd: {target}: No such file or directory\n",
                exit_code=1,
            )

        self._old_cwd = self._cwd
        self._cwd = target
        os.environ["PWD"] = str(self._cwd)
        return CommandResult(cwd=str(self._cwd), stdout="", exit_code=0)

    def execute(self, command: str) -> CommandResult:
        command = command.strip()
        if not command:
            return CommandResult(cwd=str(self._cwd), stderr="empty command\n", exit_code=1)

        stripped = command.lstrip()
        if stripped.startswith("cd") and (len(stripped) == 2 or stripped[2] in " \t"):
            return self._handle_cd(command)

        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self._cwd),
                capture_output=True,
                text=True,
                env=os.environ.copy(),
                **_subprocess_run_kwargs(),
            )
        except Exception as e:
            err = CommandResult(
                cwd=str(self._cwd),
                stderr=str(e) + "\n",
                exit_code=1,
                error=type(e).__name__,
            )
            if is_jarvis_command(command):
                return err.model_copy(update={"jarvis": parse_jarvis_stdout(err.stdout)})
            return err

        result = CommandResult(
            cwd=str(self._cwd),
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            exit_code=proc.returncode or 0,
        )
        if is_jarvis_command(command):
            result = result.model_copy(update={"jarvis": parse_jarvis_stdout(result.stdout)})
        return result
