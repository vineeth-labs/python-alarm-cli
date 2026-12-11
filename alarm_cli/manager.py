"""AlarmManager: the thread-safe in-memory alarm store.

The REPL (main thread) calls add/delete/dismiss/list; the scheduler thread
calls tick(). All state changes happen under one lock. Methods return copies
of alarms so callers never touch shared state.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import replace
from datetime import datetime, time, timedelta
from typing import Callable

from .models import Alarm, AlarmError, AlarmStatus
from .schedule import next_occurrence

Clock = Callable[[], datetime]
Notifier = Callable[[Alarm], None]

DEFAULT_RING_INTERVAL = timedelta(seconds=5)


class AlarmManager:
    def __init__(
        self,
        clock: Clock = datetime.now,
        notifier: Notifier | None = None,
        ring_interval: timedelta = DEFAULT_RING_INTERVAL,
    ) -> None:
        self._clock = clock
        self._notifier = notifier
        self._ring_interval = ring_interval
        self._alarms: dict[int, Alarm] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    def now(self) -> datetime:
        """The current time, from the same clock that schedules alarms."""
        return self._clock()

    def add(
        self,
        t: time,
        label: str | None = None,
        repeat: frozenset[int] | None = None,
    ) -> Alarm:
        if repeat is not None and not repeat:
            raise AlarmError("A recurring alarm needs at least one day")
        label = label.strip() if label else None
        with self._lock:
            now = self._clock()
            alarm = Alarm(
                id=next(self._ids),
                time=t,
                fire_at=next_occurrence(t, repeat, after=now),
                label=label or None,
                repeat=repeat,
            )
            self._alarms[alarm.id] = alarm
            return replace(alarm)

    def delete(self, alarm_id: int) -> Alarm:
        with self._lock:
            alarm = self._get(alarm_id)
            if alarm.status is AlarmStatus.RINGING:
                raise AlarmError(
                    f"Alarm #{alarm_id} is ringing: use 'dismiss {alarm_id}' to stop it"
                )
            del self._alarms[alarm_id]
            return replace(alarm)

    def dismiss(self, alarm_id: int | None = None) -> list[Alarm]:
        """Stop one ringing alarm, or all of them when ``alarm_id`` is None.

        One-time alarms are removed; recurring alarms move to their next
        occurrence (FR-R3). Returns the dismissed alarms as they are after
        dismissal (recurring ones show their new ``fire_at``).
        """
        with self._lock:
            now = self._clock()
            if alarm_id is None:
                targets = [
                    a for a in self._alarms.values() if a.status is AlarmStatus.RINGING
                ]
                if not targets:
                    raise AlarmError("No alarms are ringing")
            else:
                alarm = self._get(alarm_id)
                if alarm.status is not AlarmStatus.RINGING:
                    raise AlarmError(f"Alarm #{alarm_id} is not ringing")
                targets = [alarm]

            dismissed = []
            for alarm in targets:
                if alarm.is_recurring:
                    alarm.fire_at = next_occurrence(
                        alarm.time, alarm.repeat, after=max(alarm.fire_at, now)
                    )
                    alarm.status = AlarmStatus.SCHEDULED
                    alarm.last_rang_at = None
                else:
                    del self._alarms[alarm.id]
                dismissed.append(replace(alarm))
            return dismissed

    def list(self) -> list[Alarm]:
        with self._lock:
            alarms = sorted(self._alarms.values(), key=lambda a: (a.fire_at, a.id))
            return [replace(a) for a in alarms]

    def tick(self, now: datetime | None = None) -> list[Alarm]:
        """Fire due alarms and re-ring ringing ones whose interval has passed.

        Calls the notifier for every alarm that rings on this tick (outside
        the lock, so a notifier may safely call back into the manager) and
        returns those alarms.
        """
        with self._lock:
            now = now if now is not None else self._clock()
            ringing = []
            for alarm in sorted(self._alarms.values(), key=lambda a: (a.fire_at, a.id)):
                if alarm.status is AlarmStatus.SCHEDULED and alarm.fire_at <= now:
                    alarm.status = AlarmStatus.RINGING
                elif not (
                    alarm.status is AlarmStatus.RINGING
                    and alarm.last_rang_at is not None
                    # abs(): keep ringing if the clock is set back, e.g. by DST.
                    and abs(now - alarm.last_rang_at) >= self._ring_interval
                ):
                    continue
                alarm.last_rang_at = now
                ringing.append(replace(alarm))

        if self._notifier is not None:
            for alarm in ringing:
                self._notifier(alarm)
        return ringing

    def _get(self, alarm_id: int) -> Alarm:
        try:
            return self._alarms[alarm_id]
        except KeyError:
            raise AlarmError(f"No alarm with ID {alarm_id}") from None
