"""
Drive Cursor via keyboard only: focus → Escape (unfocus chat) → refocus window →
open chat → clear → paste → Enter.

After /run quiescence, ``dismiss_chat`` unfocuses chat (default: Escape).

Requires: DISPLAY (X11/Wayland), wmctrl (recommended), pyautogui, pyperclip.
Configure with env: CURSOR_WM_NAME, CURSOR_WINDOW_PICK (last|first), CURSOR_CHAT_HOTKEY,
CURSOR_PREFLIGHT_ESCAPE / CURSOR_PREFLIGHT_REFOCUS (1|0), CURSOR_CHAT_DISMISS, delays.
"""

from __future__ import annotations

import os
import subprocess
import time
from typing import Optional

try:
    import pyautogui
    import pyperclip

    pyautogui.FAILSAFE = True
except ImportError:  # pragma: no cover
    pyautogui = None  # type: ignore[assignment]
    pyperclip = None  # type: ignore[assignment]

# Tunables (seconds / names)
CURSOR_WM_NAME = os.environ.get("CURSOR_WM_NAME", "Cursor")
# When multiple windows match: "last" = last in wmctrl -l (usually newest / last opened), "first" = oldest.
CURSOR_WINDOW_PICK = os.environ.get("CURSOR_WINDOW_PICK", "last").strip().lower()
# Comma-separated keys for pyautogui.hotkey, e.g. "ctrl,l" → open chat
CURSOR_CHAT_HOTKEY = os.environ.get("CURSOR_CHAT_HOTKEY", "ctrl,l")
# After /run quiescence: unfocus / dismiss chat. "escape" | "toggle" (same as CURSOR_CHAT_HOTKEY) | "ctrl,l" style
CURSOR_CHAT_DISMISS = os.environ.get("CURSOR_CHAT_DISMISS", "escape").strip().lower()
# Before opening chat: Escape clears stuck chat/editor focus (then optional second wmctrl focus).
CURSOR_PREFLIGHT_ESCAPE = os.environ.get("CURSOR_PREFLIGHT_ESCAPE", "1").strip().lower()
CURSOR_PREFLIGHT_REFOCUS = os.environ.get("CURSOR_PREFLIGHT_REFOCUS", "1").strip().lower()
DELAY_AFTER_FOCUS = float(os.environ.get("CURSOR_DELAY_FOCUS", "0.4"))
DELAY_AFTER_PREFLIGHT_ESCAPE = float(os.environ.get("CURSOR_DELAY_PREFLIGHT_ESCAPE", "0.25"))
DELAY_AFTER_PREFLIGHT_REFOCUS = float(os.environ.get("CURSOR_DELAY_PREFLIGHT_REFOCUS", "0.25"))
DELAY_AFTER_CHAT = float(os.environ.get("CURSOR_DELAY_CHAT", "0.9"))
DELAY_AFTER_PASTE = float(os.environ.get("CURSOR_DELAY_PASTE", "0.35"))
DELAY_AFTER_DISMISS = float(os.environ.get("CURSOR_DELAY_DISMISS", "0.2"))


def _hotkey_parts(spec: str) -> list[str]:
    return [p.strip().lower() for p in spec.split(",") if p.strip()]


def _env_flag(name: str, raw: str) -> bool:
    return raw not in ("0", "false", "off", "none", "")


def _wmctrl_window_title(line: str) -> tuple[Optional[str], str]:
    """Return (hex_window_id, title) from one `wmctrl -l` line."""
    parts = line.split(None, 3)
    if len(parts) < 4:
        return None, ""
    return parts[0], parts[3]


def focus_cursor_window(window_substring: Optional[str] = None) -> tuple[bool, str]:
    """
    Focus a Cursor window. Uses `wmctrl -l` and picks the last (or first) title match
    so the newest instance is used instead of wmctrl -a's first match.
    """
    name = (window_substring or CURSOR_WM_NAME).lower()
    pick_last = CURSOR_WINDOW_PICK != "first"
    try:
        r = subprocess.run(
            ["wmctrl", "-l"],
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or "wmctrl -l failed").strip()

        matches: list[str] = []
        for line in r.stdout.splitlines():
            wid, title = _wmctrl_window_title(line)
            if wid is None:
                continue
            if name in title.lower():
                matches.append(wid)

        if not matches:
            return False, f'no window whose title contains "{window_substring or CURSOR_WM_NAME}"'

        win_id = matches[-1] if pick_last else matches[0]
        r2 = subprocess.run(
            ["wmctrl", "-ia", win_id],
            capture_output=True,
            text=True,
        )
        if r2.returncode != 0:
            return False, (r2.stderr or r2.stdout or "wmctrl -ia failed").strip()
        return True, ""
    except FileNotFoundError:
        return False, "wmctrl not installed (apt install wmctrl)"
    except Exception as e:
        return False, str(e)


def send_prompt(
    prompt: str,
    *,
    retries: int = 3,
    skip_focus: bool = False,
) -> tuple[bool, str]:
    """
    Focus Cursor (unless skip_focus), Escape to unfocus chat, optionally wmctrl-focus again,
    open chat, clear input, paste prompt, press Enter.
    """
    if pyautogui is None or pyperclip is None:
        return False, "pyautogui/pyperclip not installed"

    if not prompt.strip():
        return False, "empty prompt"

    last_err = ""
    for attempt in range(retries):
        try:
            time.sleep(0.2)
            if not skip_focus:
                ok, err = focus_cursor_window()
                if not ok:
                    last_err = err
                    time.sleep(0.8)
                    continue
                time.sleep(DELAY_AFTER_FOCUS)

                if _env_flag("CURSOR_PREFLIGHT_ESCAPE", CURSOR_PREFLIGHT_ESCAPE):
                    pyautogui.press("escape")
                    time.sleep(DELAY_AFTER_PREFLIGHT_ESCAPE)

                if _env_flag("CURSOR_PREFLIGHT_REFOCUS", CURSOR_PREFLIGHT_REFOCUS):
                    ok2, err2 = focus_cursor_window()
                    if not ok2:
                        last_err = err2
                        time.sleep(0.8)
                        continue
                    time.sleep(DELAY_AFTER_PREFLIGHT_REFOCUS)

            keys = _hotkey_parts(CURSOR_CHAT_HOTKEY)
            if keys:
                pyautogui.hotkey(*keys)
            time.sleep(DELAY_AFTER_CHAT)

            pyautogui.hotkey("ctrl", "a")
            pyautogui.press("backspace")

            pyperclip.copy(prompt)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(DELAY_AFTER_PASTE)
            pyautogui.press("enter")
            return True, ""
        except Exception as e:
            last_err = str(e)
            time.sleep(1.0 * (attempt + 1))

    return False, last_err or "send_prompt failed"


def dismiss_chat() -> tuple[bool, str]:
    """
    Focus Cursor, then leave chat focus / close chat panel (after quiescence).

    Configure ``CURSOR_CHAT_DISMISS``:
    - ``escape`` (default): single Escape (returns focus toward the editor)
    - ``toggle``: press ``CURSOR_CHAT_HOTKEY`` again (if your build toggles chat closed)
    - ``ctrl,l`` or ``ctrl,shift,l``: comma-separated keys for ``pyautogui.hotkey``
    - ``none`` / ``off``: skip (no keys sent)
    """
    if pyautogui is None:
        return False, "pyautogui not installed"

    spec = CURSOR_CHAT_DISMISS
    if spec in ("none", "off", "0", "false"):
        return True, ""

    try:
        ok, err = focus_cursor_window()
        if not ok:
            return False, err
        time.sleep(DELAY_AFTER_FOCUS)

        if spec == "toggle":
            keys = _hotkey_parts(CURSOR_CHAT_HOTKEY)
            if keys:
                pyautogui.hotkey(*keys)
        elif "," in spec:
            parts = [p.strip().lower() for p in spec.split(",") if p.strip()]
            if len(parts) >= 2:
                pyautogui.hotkey(*parts)
            elif len(parts) == 1:
                pyautogui.press(parts[0])
            else:
                return False, "empty CURSOR_CHAT_DISMISS"
        else:
            pyautogui.press(spec)

        time.sleep(DELAY_AFTER_DISMISS)
        return True, ""
    except Exception as e:
        return False, str(e)
