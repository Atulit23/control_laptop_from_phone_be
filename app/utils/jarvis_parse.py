from __future__ import annotations

import json
import shlex

from pydantic import ValidationError

from app.models.jarvis import JarvisAttachment, JarvisParsed


def is_jarvis_command(command: str) -> bool:
    parts = shlex.split(command.strip())
    return bool(parts and parts[0].lower() == "jarvis")


def parse_jarvis_stdout(stdout: str) -> JarvisAttachment:
    text = stdout.strip()
    if not text:
        return JarvisAttachment(parse_error="empty stdout")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return JarvisAttachment(parse_error=f"stdout is not valid JSON: {e}")

    if not isinstance(data, dict):
        return JarvisAttachment(parse_error="JSON root must be an object")

    try:
        parsed = JarvisParsed.model_validate(data)
    except ValidationError as e:
        return JarvisAttachment(raw=data, parse_error=str(e))

    return JarvisAttachment(parsed=parsed, raw=data)
