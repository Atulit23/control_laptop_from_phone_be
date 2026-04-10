"""Full-screen capture for the display the server can access (X11/Wayland + pyautogui)."""

from __future__ import annotations

import asyncio
import logging
from io import BytesIO
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

logger = logging.getLogger(__name__)

router = APIRouter(tags=["screenshot"])

try:
    import pyautogui
except ImportError:  # pragma: no cover
    pyautogui = None  # type: ignore[assignment]


def _capture(format_: Literal["png", "jpeg"]) -> tuple[bytes, str]:
    if pyautogui is None:
        raise RuntimeError("pyautogui is not installed")

    img = pyautogui.screenshot()
    buf = BytesIO()
    if format_ == "png":
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png"

    rgb = img.convert("RGB") if img.mode != "RGB" else img
    rgb.save(buf, format="JPEG", quality=88, optimize=True)
    return buf.getvalue(), "image/jpeg"


@router.get("/screenshot")
async def screenshot(
    image_format: Literal["png", "jpeg"] = Query(
        "png",
        description="Image format: png (lossless) or jpeg (smaller).",
        alias="format",
    ),
) -> Response:
    """
    Capture the current screen (all monitors as one image where supported) and return raw bytes.

    Requires a graphical session: ``DISPLAY`` (X11) or equivalent; headless servers will fail.
    """
    try:
        data, media_type = await asyncio.to_thread(_capture, image_format)
    except Exception as e:
        logger.warning("screenshot failed: %s", e)
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not capture the screen. Ensure DISPLAY is set, a session is active, "
                "and pyautogui can access the display. "
                f"({e!s})"
            ),
        ) from e

    return Response(content=data, media_type=media_type)
