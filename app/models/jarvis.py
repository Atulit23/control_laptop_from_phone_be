from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class JarvisOutputItem(BaseModel):
    """One element of the `output` array from jarvis stdout JSON."""

    model_config = ConfigDict(extra="allow")

    type: Optional[str] = None
    content: Optional[str] = None
    reasoning: Optional[str] = None


class JarvisParsed(BaseModel):
    """Shape of JSON jarvis prints to stdout (e.g. `output` list)."""

    model_config = ConfigDict(extra="allow")

    output: list[JarvisOutputItem] = Field(default_factory=list)


class JarvisAttachment(BaseModel):
    """Extra fields when the command starts with `jarvis`."""

    parsed: Optional[JarvisParsed] = None
    raw: Optional[dict[str, Any]] = None
    parse_error: Optional[str] = None
