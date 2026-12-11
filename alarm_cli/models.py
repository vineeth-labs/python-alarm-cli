"""Core data types."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
from enum import Enum


class AlarmError(Exception):
    """A user-facing error: the message is safe to print as-is."""


class AlarmStatus(Enum):
    SCHEDULED = "scheduled"
    RINGING = "ringing"


@dataclass
class Alarm:
    id: int
    time: time  # wall-clock time of day, e.g. 07:30
    fire_at: datetime  # next absolute local datetime to fire
    label: str | None
    repeat: frozenset[int] | None = None  # weekdays 0=Mon..6=Sun; None = one-time
    status: AlarmStatus = AlarmStatus.SCHEDULED
    last_rang_at: datetime | None = None

    @property
    def is_recurring(self) -> bool:
        return self.repeat is not None

    @property
    def display_label(self) -> str:
        return self.label if self.label else "(no label)"
