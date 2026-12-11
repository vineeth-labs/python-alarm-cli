"""Time and repeat-pattern parsing, and next-occurrence calculation.

All datetimes are naive local wall-clock times, so a daily 07:00 alarm
stays at 07:00 across daylight-saving changes (FR-R5).
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta

from .models import AlarmError

DAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

ALL_DAYS = frozenset(range(7))
WEEKDAYS = frozenset(range(5))
WEEKENDS = frozenset({5, 6})

_NAMED_PATTERNS = {
    "daily": ALL_DAYS,
    "weekdays": WEEKDAYS,
    "weekends": WEEKENDS,
}

_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")

_PATTERN_HELP = "use daily, weekdays, weekends, or days like mon,wed,fri"


def parse_time(text: str) -> time:
    """Parse a 24-hour ``H:MM`` / ``HH:MM`` string (FR-1)."""
    match = _TIME_RE.match(text.strip())
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        if hour <= 23 and minute <= 59:
            return time(hour, minute)
    raise AlarmError(f"Invalid time '{text}': use 24-hour HH:MM, e.g. 07:30 or 19:45")


def parse_repeat(text: str) -> frozenset[int]:
    """Parse a repeat pattern into a set of weekdays (0=Mon..6=Sun)."""
    pattern = text.strip().lower()
    if not pattern:
        raise AlarmError(f"Missing repeat pattern: {_PATTERN_HELP}")
    if pattern in _NAMED_PATTERNS:
        return _NAMED_PATTERNS[pattern]

    days = set()
    for part in pattern.split(","):
        if part not in DAY_NAMES:
            raise AlarmError(f"Invalid repeat pattern '{text}': {_PATTERN_HELP}")
        days.add(DAY_NAMES.index(part))
    return frozenset(days)


def format_repeat(days: frozenset[int] | None) -> str:
    """Human-readable repeat pattern, the inverse of parse_repeat."""
    if days is None:
        return "once"
    for name, value in _NAMED_PATTERNS.items():
        if days == value:
            return name
    return ",".join(DAY_NAMES[d] for d in sorted(days))


def next_occurrence(t: time, days: frozenset[int] | None, after: datetime) -> datetime:
    """First datetime at time ``t`` strictly later than ``after`` on a matching day.

    ``days=None`` means any day matches (the one-time rule from FR-2).
    """
    if days is not None and not days:
        raise ValueError("days must be None or a non-empty set")
    # 8 candidates (today + 7 days) always covers a single-day pattern whose
    # time today has already passed.
    for offset in range(8):
        day = after.date() + timedelta(days=offset)
        candidate = datetime.combine(day, t)
        if candidate > after and (days is None or day.weekday() in days):
            return candidate
    raise AssertionError("unreachable: a matching day exists within 8 days")
