from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.models.jarvis import JarvisAttachment


class ExecuteRequest(BaseModel):
    command: str = Field(..., min_length=1, description="Shell command (e.g. cd foo, mkdir bar, code .)")


class CommandResult(BaseModel):
    cwd: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    error: Optional[str] = None
    jarvis: Optional[JarvisAttachment] = Field(
        default=None,
        description="When the command starts with `jarvis`, stdout JSON is parsed into this object.",
    )
