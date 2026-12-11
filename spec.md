# Alarm CLI — MVP Spec

## 1. Overview

An interactive command-line alarm clock written in Python. The user starts the app once, and it stays open as a prompt (a REPL). From that prompt they can set several alarms, each with an optional label. An alarm rings either once or on a repeating schedule (daily, weekdays, weekends or chosen days of the week). When an alarm goes off, it keeps ringing until the user dismisses it. The app exits only when the user quits.

**MVP constraints**
- Alarms live in memory only. Quitting the app loses them.
- Standard library only: no third-party dependencies at runtime.
- Targets macOS and Linux terminals, Python 3.10+.

## 2. User Experience

### Starting the app
```
$ python -m alarm_cli
Alarm CLI — type 'help' for commands.
alarm>
```

### Example session
```
alarm> add 07:30 Wake up
Alarm #1 set for 07:30 (tomorrow) — "Wake up"
alarm> add 14:05 Standup
Alarm #2 set for 14:05 (today) — "Standup"
alarm> add 09:00 --repeat weekdays Gym
Alarm #3 set for 09:00, repeats weekdays, next: Mon — "Gym"
alarm> list
 ID  TIME   NEXT      REPEAT    LABEL      STATUS
  1  07:30  tomorrow  once      Wake up    scheduled
  2  14:05  today     once      Standup    scheduled
  3  09:00  Mon       weekdays  Gym        scheduled
alarm>
⏰ ALARM #2 — "Standup" (14:05) — type 'dismiss 2' or 'dismiss' to stop
alarm> dismiss
Dismissed alarm #2 — "Standup"
alarm> quit
Bye.
```

## 3. Commands

| Command | Description |
|---|---|
| `add <HH:MM> [--repeat <pattern>] [label...]` | Schedule an alarm. Without `--repeat` it rings once. `-r` is short for `--repeat`, and the option may appear anywhere after the time. Every other word after the time is the label, which is optional. |
| `list` | Show every alarm with its ID, time, next day it rings (today, tomorrow or a weekday name), repeat pattern, label and status. |
| `delete <id>` | Permanently remove an alarm, recurring ones included. Use `dismiss` for one that is ringing. |
| `dismiss [id]` | Stop a ringing alarm. A one-time alarm is then removed, and a recurring one is scheduled for its next occurrence. Without an ID, stops every alarm that is ringing. |

**Repeat patterns** (case-insensitive):

| Pattern | Rings on |
|---|---|
| `daily` | Every day |
| `weekdays` | Mon–Fri |
| `weekends` | Sat–Sun |
| `mon,wed,fri` | The listed days, separated by commas with no spaces. Each day is `mon`, `tue`, `wed`, `thu`, `fri`, `sat` or `sun`. |

Examples: `add 06:45 -r daily Wake up`, `add 18:00 Gym --repeat mon,wed,fri`.
| `help` | Show the commands. |
| `quit` / `exit` / Ctrl-D | Exit the app. Ctrl-C at the prompt does not exit; it clears the line. |

Command names are case-insensitive.

## 4. Functional Requirements

### 4.1 Setting alarms
- **FR-1** Time is given in 24-hour `HH:MM` format (`7:30`, `07:30` and `19:45` are all valid).
- **FR-2** If the time has already passed today, the alarm is set for the same time tomorrow. The confirmation message says whether it is "today" or "tomorrow".
- **FR-3** IDs are integers that start at 1 and go up. An ID is never reused while the app is running.
- **FR-4** Several alarms may share the same time, and each one rings on its own.
- **FR-5** Labels are optional. With no label, the app shows `(no label)`.

### 4.2 Recurring alarms
- **FR-R1** `--repeat <pattern>` makes an alarm recurring. Patterns are listed in section 3. An invalid pattern, `--repeat` with no pattern after it, or `--repeat` given twice is an error, and no alarm is created.
- **FR-R2** The first occurrence is the earliest matching day at that time, counting today if the time hasn't passed yet. For example, `weekdays` set at 10:00 on Saturday for 09:00 first rings on Monday.
- **FR-R3** After a recurring alarm is dismissed, it returns to `scheduled` for its next matching occurrence that is later than both its previous fire time and the current time. It stays in `list` until it is deleted.
- **FR-R4** If occurrences were missed (for example while the machine slept), the alarm rings only once and then moves to the next future occurrence. Missed occurrences do not pile up.
- **FR-R5** Times are local wall-clock times. A daily 07:00 alarm rings at 07:00 local time even across a daylight-saving change.

### 4.3 Alarm lifecycle
```
                    ┌──────(dismiss, recurring: next occurrence)──────┐
                    ▼                                                 │
scheduled ──(time reached)──▶ ringing ──(dismiss, one-time)──▶ removed
    │                                                                 ▲
    └────────────────────────────(delete)─────────────────────────────┘
```
- **FR-6** A one-time alarm fires once and is removed when it is dismissed. Recurring alarms follow FR-R3.
- **FR-7** An alarm fires within about 1 second of its scheduled time.
- **FR-8** If the machine sleeps past an alarm's time, the alarm fires as soon as the app checks again. Missed alarms are never dropped silently.

### 4.4 Ringing
- **FR-9** A ringing alarm prints a clear banner (`⏰ ALARM #id — "label" (HH:MM)`) and sounds the terminal bell (`\a`). On macOS it also plays a system sound with `afplay`.
- **FR-10** The bell and banner repeat every few seconds (default: 5 s) until the alarm is dismissed.
- **FR-11** The prompt keeps working while alarms ring. The user can still type any command, including `add` and `list`.
- **FR-12** Several alarms can ring at once. `dismiss` with no ID stops all of them.

### 4.5 Errors
- **FR-13** Invalid input (a bad time, an unknown ID, an unknown command) prints a one-line error, and the prompt continues. The app never crashes on user input.
- **FR-14** `delete` on a ringing alarm tells the user to `dismiss` it instead.

## 5. Design

### 5.1 Architecture
Two threads share one thread-safe alarm store:

```
┌──────────────┐   commands    ┌────────────────┐
│ REPL (main)  │──────────────▶│  AlarmManager  │◀── lock-protected
│ input() loop │◀── output ────│  (state store) │
└──────────────┘               └────────────────┘
                                       ▲
                               tick every 0.5 s
                                       │
                               ┌───────────────┐
                               │ Scheduler     │ daemon thread:
                               │ thread        │ fires due alarms,
                               └───────────────┘ re-rings ringing ones
```

- **Main thread:** reads input with `input()`, parses commands and calls `AlarmManager`.
- **Scheduler thread** (daemon): every 0.5 s it marks due alarms as `ringing` and re-announces ringing alarms whose repeat interval has passed. Because it is a daemon thread, `quit` exits cleanly.
- **Output:** a single print helper with a lock, so text from the two threads never interleaves partway through a line. After a banner, the helper prints the `alarm> ` prompt again so the user knows they can type.

> **Known MVP limitation:** with plain `input()`, a banner that appears mid-typing breaks up the visible line, but what the user has typed is kept. Fixing this cleanly needs `prompt_toolkit` (`patch_stdout`), which is deferred to a later phase.

### 5.2 Data model
```python
class AlarmStatus(Enum):
    SCHEDULED = "scheduled"
    RINGING = "ringing"

@dataclass
class Alarm:
    id: int
    time: time                 # wall-clock time of day, e.g. 07:30
    fire_at: datetime          # next absolute local datetime to fire
    label: str | None
    repeat: frozenset[int] | None = None   # weekdays 0=Mon..6=Sun; None = one-time
    status: AlarmStatus = AlarmStatus.SCHEDULED
    last_rang_at: datetime | None = None
```

The next occurrence comes from a pure function, `next_occurrence(t: time, days: frozenset[int] | None, after: datetime) -> datetime`, which returns the first matching date at time `t` that is later than `after`. When `days` is `None`, every day matches, which is the one-time rule from FR-2.

### 5.3 Testability
- `AlarmManager` takes a `clock: Callable[[], datetime]` (default `datetime.now`), so tests can control time.
- The scheduler's logic is a pure `tick(now)` method on the manager. The thread only calls `tick` in a loop, so tests call `tick()` directly and need no sleeps or real threads.
- Ringing output goes through a `notifier` callable that tests can inject.

### 5.4 Project layout
```
alarm-cli/
├── spec.md
├── README.md
├── pyproject.toml
├── alarm_cli/
│   ├── __init__.py
│   ├── __main__.py      # entry point: python -m alarm_cli
│   ├── models.py        # Alarm, AlarmStatus
│   ├── schedule.py      # parse "HH:MM" + repeat patterns; next_occurrence()
│   ├── manager.py       # AlarmManager: add/delete/dismiss/list/tick (thread-safe)
│   ├── scheduler.py     # background thread calling manager.tick()
│   ├── commands.py      # parse + dispatch REPL commands
│   ├── repl.py          # input loop, output lock, prompt
│   └── sound.py         # alarm sound on macOS (afplay)
└── tests/
    ├── test_schedule.py
    ├── test_manager.py
    └── test_commands.py
```

## 6. Build Phases

### Phase 0: Project setup
- `git init`, `.gitignore`, `pyproject.toml`, a venv, and `pytest` as a dev dependency.
- **Done when:** `pytest` runs (with zero tests) and `python -m alarm_cli` prints a placeholder.

### Phase 1: Core logic (no I/O)
- `models.py`, `schedule.py`, and `manager.py` with `add`, `delete`, `list`, `dismiss` and `tick(now)`.
- Unit tests cover time parsing (valid and invalid input, the rollover to tomorrow), repeat-pattern parsing, `next_occurrence` (weekday and weekend boundaries, the end of a week, a time already passed today), ID assignment, state transitions, rescheduling a recurring alarm after dismissal, missed occurrences, ringing several alarms at once, and the repeat interval.
- **Done when:** every FR-1 to FR-8, FR-R1 to FR-R5 and FR-12 to FR-14 behavior is covered by a passing test.

### Phase 2: Interactive REPL
- `commands.py` and `repl.py`: the prompt loop, `help`, the `list` table, error messages, and quitting with Ctrl-D, `quit` or `exit`, plus Ctrl-C handling.
- **Done when:** a user can add one-time and recurring alarms, see them in `list` with their repeat pattern, and delete them, and bad input never crashes the app.

### Phase 3: Ringing and dismissal
- The scheduler thread, the locked output helper, the bell and banner, and repeat ringing until `dismiss`.
- **Done when:** an alarm set one minute ahead rings, keeps ringing, and stops on `dismiss`, and two alarms at the same time both ring and are both cleared by a bare `dismiss`. A recurring alarm, once dismissed, shows in `list` with its next occurrence.

### Phase 4: Polish (optional for MVP)
- A README with usage instructions.
- Relative times, for example `add +10m Tea`.
- 12-hour input, for example `7:30pm`.

## 7. Out of Scope (post-MVP)
- Persistence (saving alarms to disk or reloading them on restart)
- Editing an existing alarm, or skipping a single occurrence of a recurring one
- Interval repeats (for example every 2 hours) and monthly or yearly repeats
- Snooze
- Custom alarm sounds, audio playback outside macOS, and OS notifications
- A rich prompt (`prompt_toolkit`) so banners do not break up typed input
- Alarms on specific dates, and time zones

## 8. Open Questions
1. Should `quit` ask for confirmation when alarms are still scheduled or ringing? (MVP default: no.)
2. Is the default 5 s re-ring interval right, and should the user be able to change it?
3. Should snooze move into the MVP? It is a small change once Phase 3 is done.
