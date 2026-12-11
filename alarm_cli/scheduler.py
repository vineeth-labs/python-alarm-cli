"""Background thread that drives AlarmManager.tick()."""

from __future__ import annotations

import threading
import traceback
from typing import Callable

from .manager import AlarmManager
from .models import Alarm

DEFAULT_TICK_SECONDS = 0.5


class Scheduler(threading.Thread):
    """Ticks the manager and hands everything that rang to ``ring``.

    Alarms that ring on the same tick are passed together, so they can be
    shown as one block. A daemon thread, so it never keeps the app alive.
    """

    def __init__(
        self,
        manager: AlarmManager,
        ring: Callable[[list[Alarm]], None],
        interval: float = DEFAULT_TICK_SECONDS,
    ) -> None:
        super().__init__(name="alarm-scheduler", daemon=True)
        self._manager = manager
        self._ring = ring
        self._interval = interval
        self._stopping = threading.Event()

    def run(self) -> None:
        while not self._stopping.wait(self._interval):
            try:
                rung = self._manager.tick()
                if rung:
                    self._ring(rung)
            except Exception:
                # If this thread died, no alarm would ever ring again.
                traceback.print_exc()

    def stop(self) -> None:
        self._stopping.set()
        self.join(timeout=1)
