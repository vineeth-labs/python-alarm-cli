"""Parse and dispatch REPL commands.

``execute`` takes one input line and returns the text to show. It does no I/O,
and every bad input comes back as a one-line error message (FR-13).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from .manager import AlarmManager
from .models import Alarm, AlarmError
from .schedule import format_repeat, parse_repeat, parse_time

ADD_USAGE = "add <HH:MM> [--repeat <pattern>] [label...]"

HELP_TEXT = f"""\
Commands:
  {ADD_USAGE}
                  set an alarm; -r is short for --repeat
  list            show all alarms
  delete <id>     remove an alarm
  dismiss [id]    stop a ringing alarm, or all of them
  help            show this help
  quit, exit      leave the app (also Ctrl-D)

Repeat patterns: daily, weekdays, weekends, or days like mon,wed,fri"""

_REPEAT_FLAGS = ("--repeat", "-r")

# Bounded so int() never sees an absurdly long string.
_ID_RE = re.compile(r"[0-9]{1,9}")


@dataclass(frozen=True)
class Result:
    output: str = ""
    quit: bool = False


def execute(line: str, manager: AlarmManager) -> Result:
    words = line.split()
    if not words:
        return Result()
    name, args = words[0].lower(), words[1:]
    try:
        if name == "add":
            return Result(_add(args, manager))
        if name == "list":
            _no_args(name, args)
            return Result(_list(manager))
        if name == "delete":
            return Result(_delete(args, manager))
        if name == "dismiss":
            return Result(_dismiss(args, manager))
        if name == "help":
            _no_args(name, args)
            return Result(HELP_TEXT)
        if name in ("quit", "exit"):
            _no_args(name, args)
            return Result("Bye.", quit=True)
        raise AlarmError(f"Unknown command '{words[0]}': type 'help' for commands")
    except AlarmError as error:
        return Result(str(error))


def _add(args: list[str], manager: AlarmManager) -> str:
    if not args:
        raise AlarmError(f"Usage: {ADD_USAGE}")
    t = parse_time(args[0])

    repeat = None
    label_words = []
    rest = iter(args[1:])
    for word in rest:
        if word not in _REPEAT_FLAGS:
            label_words.append(word)
            continue
        if repeat is not None:
            raise AlarmError("--repeat can only be given once")
        # A missing pattern becomes "", which parse_repeat rejects.
        repeat = parse_repeat(next(rest, ""))

    alarm = manager.add(t, " ".join(label_words), repeat)
    day = _day_name(alarm.fire_at, manager.now())
    if alarm.is_recurring:
        when = f"{alarm.time:%H:%M}, repeats {format_repeat(alarm.repeat)}, next: {day}"
    else:
        when = f"{alarm.time:%H:%M} ({day})"
    return f"Alarm #{alarm.id} set for {when} — {quoted_label(alarm)}"


def _list(manager: AlarmManager) -> str:
    alarms = manager.list()
    if not alarms:
        return "No alarms set."
    now = manager.now()
    rows = [("ID", "TIME", "NEXT", "REPEAT", "LABEL", "STATUS")]
    rows += [
        (
            str(a.id),
            f"{a.time:%H:%M}",
            _day_name(a.fire_at, now),
            format_repeat(a.repeat),
            a.display_label,
            a.status.value,
        )
        for a in sorted(alarms, key=lambda a: a.id)
    ]
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    widths[0] = max(widths[0], 3)
    lines = []
    for row in rows:
        cells = [row[0].rjust(widths[0])]
        cells += [cell.ljust(width) for cell, width in zip(row[1:], widths[1:])]
        lines.append("  ".join(cells).rstrip())
    return "\n".join(lines)


def _delete(args: list[str], manager: AlarmManager) -> str:
    if len(args) != 1:
        raise AlarmError("Usage: delete <id>")
    alarm = manager.delete(_parse_id(args[0]))
    return f"Deleted alarm #{alarm.id} — {quoted_label(alarm)}"


def _dismiss(args: list[str], manager: AlarmManager) -> str:
    if len(args) > 1:
        raise AlarmError("Usage: dismiss [id]")
    alarm_id = _parse_id(args[0]) if args else None
    return "\n".join(
        f"Dismissed alarm #{a.id} — {quoted_label(a)}"
        for a in manager.dismiss(alarm_id)
    )


def _no_args(name: str, args: list[str]) -> None:
    if args:
        raise AlarmError(f"Usage: {name}")


def _parse_id(text: str) -> int:
    if not _ID_RE.fullmatch(text):
        raise AlarmError(f"Invalid ID '{text}': use a number from 'list'")
    return int(text)


def _day_name(fire_at: datetime, now: datetime) -> str:
    days_ahead = (fire_at.date() - now.date()).days
    if days_ahead == 0:
        return "today"
    if days_ahead == 1:
        return "tomorrow"
    return f"{fire_at:%a}"


def quoted_label(alarm: Alarm) -> str:
    return f'"{alarm.label}"' if alarm.label else alarm.display_label
