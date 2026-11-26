"""Per-model request budget, persisted by reading runs.jsonl.

Why runs.jsonl and not a separate counter file: the log already records every
attempt, so deriving the budget from it means the two can never disagree.

Limits (observed on the AI Studio dashboard): TTS = 3 RPM, 10 RPD per model.
The daily window starts at QUOTA_RESET_UTC_HOUR (08:00 UTC = 11:00 EAT while
the US is on standard time). Calls made outside this pipeline (e.g. in AI
Studio) are invisible to this ledger, so it can under-count, never over-count.
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

from .runlog import MODEL_CALL, read_records


class QuotaExhausted(RuntimeError):
    pass


def window_start(now: dt.datetime, reset_utc_hour: int) -> dt.datetime:
    """Start of the current daily quota window, in UTC."""
    now = now.astimezone(dt.timezone.utc)
    start = now.replace(hour=reset_utc_hour, minute=0, second=0, microsecond=0)
    if now < start:
        start -= dt.timedelta(days=1)
    return start


def _parse(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts)


def attempts_in_window(model: str, reset_utc_hour: int, now: dt.datetime | None = None,
                       runs_file: Path | None = None) -> list[dt.datetime]:
    now = now or dt.datetime.now(dt.timezone.utc)
    start = window_start(now, reset_utc_hour)
    stamps = []
    for r in read_records(runs_file):
        if r.get("call_type") != MODEL_CALL or r.get("model") != model:
            continue
        if not r.get("counts_against_quota"):
            continue
        ts = _parse(r["ts"])
        if ts >= start:
            stamps.append(ts)
    return sorted(stamps)


def remaining_today(model: str, daily_limit: int, reset_utc_hour: int,
                    runs_file: Path | None = None) -> int:
    used = len(attempts_in_window(model, reset_utc_hour, runs_file=runs_file))
    return max(daily_limit - used, 0)


def ensure_budget(model: str, daily_limit: int, reset_utc_hour: int,
                  runs_file: Path | None = None) -> int:
    """Raise QuotaExhausted if no attempts remain today; return remaining count."""
    remaining = remaining_today(model, daily_limit, reset_utc_hour, runs_file)
    if remaining <= 0:
        raise QuotaExhausted(
            f"{model}: local ledger shows {daily_limit} attempts already used in this quota window"
        )
    return remaining


def wait_for_rate_slot(model: str, min_interval_s: float, reset_utc_hour: int,
                       runs_file: Path | None = None, sleep=time.sleep) -> float:
    """Sleep until min_interval_s has passed since this model's last attempt.

    Returns the number of seconds slept (0 if none was needed).
    """
    stamps = attempts_in_window(model, reset_utc_hour, runs_file=runs_file)
    if not stamps:
        return 0.0
    elapsed = (dt.datetime.now(dt.timezone.utc) - stamps[-1]).total_seconds()
    wait = max(0.0, min_interval_s - elapsed)
    if wait > 0:
        sleep(wait)
    return wait
