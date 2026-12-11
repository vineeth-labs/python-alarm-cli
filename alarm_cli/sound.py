"""Audible alarm on macOS, using the built-in ``afplay``."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Callable

SOUND_FILE = "/System/Library/Sounds/Glass.aiff"


def system_sound() -> Callable[[], None] | None:
    """A function that plays the alarm sound, or None if this system can't.

    Elsewhere than macOS the terminal bell is the only sound.
    """
    player = shutil.which("afplay")
    if sys.platform != "darwin" or player is None or not os.path.exists(SOUND_FILE):
        return None
    return _Player([player, SOUND_FILE]).play


class _Player:
    def __init__(self, command: list[str]) -> None:
        self._command = command
        self._process: subprocess.Popen | None = None

    def play(self) -> None:
        """Start the sound without waiting for it to finish."""
        # Never stack copies; poll() also reaps the finished process.
        if self._process is not None and self._process.poll() is None:
            return
        try:
            self._process = subprocess.Popen(
                self._command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass  # the banner and bell have already gone out
