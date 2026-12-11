# Alarm CLI ⏰

An alarm clock that lives in your terminal. Start it once, set as many alarms as you like at its prompt, and each one rings until you dismiss it.

- One-time and repeating alarms (daily, weekdays, weekends or chosen days)
- Several alarms at once, each with an optional label
- Banner and terminal bell, plus a system sound on macOS
- Pure Python, with no runtime dependencies

## Requirements

- Python 3.10 or later
- macOS or Linux

## Quick start

From the project folder:

```sh
python3 -m alarm_cli
```

Check `python3 --version` first. The `python3` that ships with Apple's command line tools can be older than 3.10, in which case use a newer one by name, such as `python3.12`.

To get an `alarm-cli` command instead, install the project into a virtual environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
alarm-cli
```

## Example

Starting on a Friday at noon:

```text
Alarm CLI — type 'help' for commands.
alarm> add 07:30 Wake up
Alarm #1 set for 07:30 (tomorrow) — "Wake up"
alarm> add 14:05 Standup
Alarm #2 set for 14:05 (today) — "Standup"
alarm> add 09:00 --repeat weekdays Gym
Alarm #3 set for 09:00, repeats weekdays, next: Mon — "Gym"
alarm> list
 ID  TIME   NEXT      REPEAT    LABEL    STATUS
  1  07:30  tomorrow  once      Wake up  scheduled
  2  14:05  today     once      Standup  scheduled
  3  09:00  Mon       weekdays  Gym      scheduled
alarm>
⏰ ALARM #2 — "Standup" (14:05) — type 'dismiss 2' or 'dismiss' to stop
alarm> dismiss
Dismissed alarm #2 — "Standup"
alarm> quit
Bye.
```

## Commands

| Command | What it does |
|---|---|
| `add <HH:MM> [--repeat <pattern>] [label...]` | Set an alarm. `-r` is short for `--repeat`. |
| `list` | Show all alarms and when each rings next. |
| `delete <id>` | Remove an alarm. A ringing alarm has to be dismissed instead. |
| `dismiss [id]` | Stop one ringing alarm, or all of them if you leave out the ID. |
| `help` | Show the commands. |
| `quit`, `exit` | Leave the app. Ctrl-D does the same. |

Ctrl-C clears the line you're typing without leaving the app.

### Setting times

Times use the 24-hour clock, so `7:30`, `07:30` and `19:45` all work. If the time has already passed today, the alarm is set for tomorrow.

Everything after the time that isn't `--repeat` or its pattern becomes the label. You don't need quotes, and any you type are kept as part of the label.

### Repeating alarms

| Pattern | Rings on |
|---|---|
| `daily` | Every day |
| `weekdays` | Monday to Friday |
| `weekends` | Saturday and Sunday |
| `mon,wed,fri` | The days you list: `mon` `tue` `wed` `thu` `fri` `sat` `sun`, separated by commas with no spaces |

```text
add 06:45 -r daily Wake up
add 18:00 Gym --repeat mon,wed,fri
```

## When an alarm rings

The banner and bell repeat every 5 seconds until you dismiss the alarm, and you can keep using the prompt in the meantime. Dismissing a one-time alarm removes it. A repeating alarm stays in `list` and moves to its next day.

On macOS each ring also plays the Glass system sound. To use another, change `SOUND_FILE` in `alarm_cli/sound.py` to a file from `/System/Library/Sounds/`.

## Good to know

- **Alarms are not saved.** Quitting the app loses all of them.
- **The app has to be running** for alarms to ring, and it can't wake a sleeping computer. An alarm missed during sleep starts ringing when the computer wakes. A repeating alarm that missed several days rings for them only once.
- **Check your volume.** A muted Mac won't play the sound.
- **Typing while an alarm rings** splits the line on screen. What you typed is still there, so finish it and press Enter.

## Development

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

| File in `alarm_cli/` | Role |
|---|---|
| `models.py` | The alarm data types |
| `schedule.py` | Time and repeat parsing, next-occurrence calculation |
| `manager.py` | Thread-safe in-memory alarm store |
| `scheduler.py` | Background thread that fires due alarms |
| `commands.py` | Command parsing and output text |
| `repl.py` | Prompt loop and terminal output |
| `sound.py` | The macOS alarm sound |

The full requirements and design are in [spec.md](spec.md).
