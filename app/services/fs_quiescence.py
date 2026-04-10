"""
Wait until the text snapshot of `root` is unchanged for N consecutive polls (disk quiet).

Uses periodic snapshots (default 5s), not the watchdog library — simple and predictable.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional

from app.services.workspace_diff import snapshot_text_files

logger = logging.getLogger(__name__)


def delta_from_baseline(
    baseline: dict[str, str],
    now: dict[str, str],
    *,
    max_list: int = 40,
) -> dict[str, Any]:
    """
    Paths and counts vs the pre-prompt snapshot (baseline never updates during a run).

    Lists are capped at `max_list` entries each; use ``counts`` for full totals.
    """
    created = sorted(p for p in now if p not in baseline)
    deleted = sorted(p for p in baseline if p not in now)
    modified = sorted(p for p in now if p in baseline and now[p] != baseline[p])

    def cap(xs: list[str]) -> tuple[list[str], bool]:
        if len(xs) > max_list:
            return xs[:max_list], True
        return xs, False

    c1, t1 = cap(created)
    c2, t2 = cap(deleted)
    c3, t3 = cap(modified)
    return {
        "created": c1,
        "deleted": c2,
        "modified_paths": c3,
        "counts": {
            "created": len(created),
            "deleted": len(deleted),
            "modified": len(modified),
        },
        "paths_truncated": t1 or t2 or t3,
    }


async def wait_for_quiescence(
    root: Path,
    baseline: dict[str, str],
    *,
    interval_s: float = 5.0,
    consecutive_quiet: int = 5,
    require_change_from_baseline: bool = False,
    on_tick: Optional[Callable[[dict[str, Any]], Awaitable[None]]] = None,
) -> dict[str, Any]:
    """
    Poll every `interval_s`: if current snapshot equals the previous poll for
    `consecutive_quiet` times in a row, return.

    ``baseline`` is the pre-prompt text snapshot; it does not update mid-run.
    ``stable_count`` counts consecutive polls where the tree matched the *previous*
    poll (disk quiet), not whether it matches ``baseline``.
    ``seen_change_from_baseline`` becomes true once any poll differs from
    ``baseline`` and stays true for the rest of the wait.

    If `require_change_from_baseline` is True, do not finish until the tree has
    differed from `baseline` at least once (avoids stopping before a slow first write).
    If the agent never writes, that can wait indefinitely.
    """
    root = root.resolve()
    logger.info("quiescence start root=%s interval=%ss consecutive_quiet=%s", root, interval_s, consecutive_quiet)

    def snap() -> dict[str, str]:
        return snapshot_text_files(root)

    last = await asyncio.to_thread(snap)
    seen_change = last != baseline
    stable = 0
    polls = 0

    while True:
        await asyncio.sleep(interval_s)
        polls += 1
        now = await asyncio.to_thread(snap)
        if now != baseline:
            seen_change = True

        if now == last:
            stable += 1
            ev = {
                "poll": polls,
                "stable_count": stable,
                "seen_change_from_baseline": seen_change,
                "delta_from_baseline": delta_from_baseline(baseline, now),
            }
            logger.info(
                "quiescence progress poll=%s stable=%s seen_change=%s counts=%s",
                polls,
                stable,
                seen_change,
                ev["delta_from_baseline"]["counts"],
            )
            if on_tick:
                await on_tick(ev)
            if stable >= consecutive_quiet:
                if require_change_from_baseline and not seen_change:
                    stable = 0
                    ev2 = {
                        "poll": polls,
                        "stable_count": 0,
                        "seen_change_from_baseline": False,
                        "waiting_for_first_change": True,
                        "delta_from_baseline": delta_from_baseline(baseline, now),
                    }
                    logger.info(
                        "quiescence waiting for first change from baseline poll=%s",
                        polls,
                    )
                    if on_tick:
                        await on_tick(ev2)
                    continue
                logger.info(
                    "quiescence done polls=%s seen_change_from_baseline=%s",
                    polls,
                    seen_change,
                )
                return {
                    "polls": polls,
                    "seen_change_from_baseline": seen_change,
                }
        else:
            stable = 0
            last = now
            ev = {
                "poll": polls,
                "stable_count": 0,
                "seen_change_from_baseline": seen_change,
                "delta_from_baseline": delta_from_baseline(baseline, now),
            }
            logger.info(
                "quiescence filesystem changed since last poll poll=%s counts=%s",
                polls,
                ev["delta_from_baseline"]["counts"],
            )
            if on_tick:
                await on_tick(ev)
