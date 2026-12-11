"""The interactive prompt loop and the console shared with the scheduler."""

from __future__ import annotations

import sys
import threading
from typing import Callable, TextIO

from .commands import execute, quoted_label
from .manager import AlarmManager
from .models import Alarm
from .scheduler import DEFAULT_TICK_SECONDS, Scheduler

PROMPT = "alarm> "
GREETING = "Alarm CLI — type 'help' for commands."
BELL = "\a"


def banner(alarm: Alarm) -> str:
    return (
        f"⏰ ALARM #{alarm.id} — {quoted_label(alarm)} ({alarm.time:%H:%M})"
        f" — type 'dismiss {alarm.id}' or 'dismiss' to stop"
    )


class Console:
    """All terminal I/O. One lock keeps the two threads' output whole."""

    def __init__(
        self,
        read: Callable[[], str] = input,
        out: TextIO | None = None,
        sound: Callable[[], None] | None = None,
    ) -> None:
        self._read = read
        self._out = out if out is not None else sys.stdout
        self._sound = sound
        self._lock = threading.Lock()
        self._at_prompt = False

    def prompt(self) -> str:
        """Show the prompt and read one line."""
        with self._lock:
            self._emit(PROMPT)
            self._at_prompt = True
        try:
            # The lock is not held here, so alarms can ring while we wait.
            return self._read()
        finally:
            with self._lock:
                self._at_prompt = False

    def write(self, text: str) -> None:
        with self._lock:
            self._emit(text + "\n")

    def ring(self, alarms: list[Alarm]) -> None:
        """Banner and bell for each alarm, restore the prompt, play the sound."""
        text = "".join(f"{BELL}{banner(alarm)}\n" for alarm in alarms)
        with self._lock:
            if self._at_prompt:
                text = f"\n{text}{PROMPT}"
            self._emit(text)
        if self._sound is not None:
            self._sound()

    def _emit(self, text: str) -> None:
        self._out.write(text)
        self._out.flush()


def run(
    manager: AlarmManager,
    console: Console | None = None,
    tick_seconds: float = DEFAULT_TICK_SECONDS,
) -> None:
    """Read and execute commands until quit, exit or Ctrl-D.

    Alarms ring from a background thread while this runs. Ctrl-C abandons the
    current line and shows a fresh prompt.
    """
    console = console if console is not None else Console()
    console.write(GREETING)
    scheduler = Scheduler(manager, console.ring, tick_seconds)
    scheduler.start()
    try:
        _loop(manager, console)
    finally:
        scheduler.stop()


def _loop(manager: AlarmManager, console: Console) -> None:
    while True:
        try:
            line = console.prompt()
        except EOFError:
            console.write("\nBye.")
            return
        except KeyboardInterrupt:
            console.write("")
            continue
        except UnicodeDecodeError:
            console.write("Could not read that line: it is not valid text")
            continue

        result = execute(line, manager)
        if result.output:
            console.write(result.output)
        if result.quit:
            return
