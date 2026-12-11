import io
from datetime import datetime, timedelta

import pytest

from alarm_cli.commands import HELP_TEXT, execute
from alarm_cli.manager import AlarmManager
from alarm_cli.repl import GREETING, PROMPT, Console, run

# 2026-12-11 is a Friday.
START = datetime(2026, 12, 11, 12, 0)


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def mgr(clock):
    return AlarmManager(clock=clock)


def out(mgr, line):
    return execute(line, mgr).output


# --- add ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "line, expected",
    [
        ("add 07:30 Wake up", 'Alarm #1 set for 07:30 (tomorrow) — "Wake up"'),
        ("add 14:05 Standup", 'Alarm #1 set for 14:05 (today) — "Standup"'),
        ("add 7:30", "Alarm #1 set for 07:30 (tomorrow) — (no label)"),
        (
            "add 09:00 --repeat weekdays Gym",
            'Alarm #1 set for 09:00, repeats weekdays, next: Mon — "Gym"',
        ),
        (
            "add 06:45 -r daily Wake up",
            'Alarm #1 set for 06:45, repeats daily, next: tomorrow — "Wake up"',
        ),
        (
            "add 18:00 Gym --repeat MON,wed,Fri",
            'Alarm #1 set for 18:00, repeats mon,wed,fri, next: today — "Gym"',
        ),
        (
            "ADD 18:00 Leg -r weekends day",
            'Alarm #1 set for 18:00, repeats weekends, next: tomorrow — "Leg day"',
        ),
        ("add 14:00 Mom's \"call", 'Alarm #1 set for 14:00 (today) — "Mom\'s "call"'),
    ],
)
def test_add_confirmation(mgr, line, expected):
    assert out(mgr, line) == expected


@pytest.mark.parametrize(
    "line, fragment",
    [
        ("add", "Usage: add"),
        ("add 25:00", "Invalid time"),
        ("add soon Tea", "Invalid time"),
        ("add --repeat daily 07:00", "Invalid time"),
        ("add 07:00 --repeat", "Missing repeat pattern"),
        ("add 07:00 Tea -r", "Missing repeat pattern"),
        ("add 07:00 -r sometimes", "Invalid repeat pattern"),
        ("add 07:00 -r mon, wed", "Invalid repeat pattern"),
        ("add 07:00 -r daily --repeat weekends", "only be given once"),
    ],
)
def test_add_errors_create_nothing(mgr, line, fragment):
    message = out(mgr, line)
    assert fragment in message
    assert "\n" not in message
    assert mgr.list() == []


# --- list --------------------------------------------------------------------


def test_list_empty(mgr):
    assert out(mgr, "list") == "No alarms set."


def test_list_table_is_in_id_order(mgr):
    for line in (
        "add 07:30 Wake up",
        "add 14:05 Standup",
        "add 09:00 --repeat weekdays Gym",
        "add 13:00",
    ):
        out(mgr, line)
    assert out(mgr, "list").splitlines() == [
        " ID  TIME   NEXT      REPEAT    LABEL       STATUS",
        "  1  07:30  tomorrow  once      Wake up     scheduled",
        "  2  14:05  today     once      Standup     scheduled",
        "  3  09:00  Mon       weekdays  Gym         scheduled",
        "  4  13:00  today     once      (no label)  scheduled",
    ]


def test_list_columns_stay_aligned_with_long_values(mgr):
    out(mgr, "add 13:00 -r mon,tue,wed,thu,fri,sat A rather long label for this one")
    out(mgr, "add 14:00 x")
    header, *rows = out(mgr, "list").splitlines()
    assert {row.index("scheduled") for row in rows} == {header.index("STATUS")}


def test_list_shows_ringing_status(mgr, clock):
    out(mgr, "add 12:01 Tea")
    clock.now += timedelta(minutes=1)
    mgr.tick()
    assert out(mgr, "list").endswith("ringing")


# --- delete and dismiss ------------------------------------------------------


def test_delete(mgr):
    out(mgr, "add 07:30 -r daily Wake up")
    assert out(mgr, "delete 1") == 'Deleted alarm #1 — "Wake up"'
    assert mgr.list() == []


def test_dismiss_all_ringing(mgr, clock):
    out(mgr, "add 12:01 Tea")
    out(mgr, "add 12:01")
    clock.now += timedelta(minutes=1)
    mgr.tick()
    assert out(mgr, "delete 1").startswith("Alarm #1 is ringing")
    assert out(mgr, "dismiss").splitlines() == [
        'Dismissed alarm #1 — "Tea"',
        "Dismissed alarm #2 — (no label)",
    ]


@pytest.mark.parametrize(
    "line, fragment",
    [
        ("delete", "Usage: delete <id>"),
        ("delete 1 2", "Usage: delete <id>"),
        ("delete one", "Invalid ID"),
        ("delete -1", "Invalid ID"),
        ("delete ²", "Invalid ID"),
        ("delete " + "9" * 5000, "Invalid ID"),
        ("delete 42", "No alarm with ID 42"),
        ("dismiss", "No alarms are ringing"),
        ("dismiss 42", "No alarm with ID 42"),
        ("dismiss 1 2", "Usage: dismiss [id]"),
        ("list all", "Usage: list"),
        ("quit now", "Usage: quit"),
        ("snooze", "Unknown command 'snooze'"),
    ],
)
def test_bad_input(mgr, line, fragment):
    result = execute(line, mgr)
    assert fragment in result.output
    assert "\n" not in result.output
    assert not result.quit


# --- help, quit, blank -------------------------------------------------------


def test_help(mgr):
    assert out(mgr, "HELP") == HELP_TEXT


@pytest.mark.parametrize("line", ["quit", "exit", "  QUIT  "])
def test_quit(mgr, line):
    assert execute(line, mgr).quit


def test_blank_line_does_nothing(mgr):
    result = execute("   ", mgr)
    assert result.output == "" and not result.quit


# --- REPL loop ---------------------------------------------------------------


def drive(mgr, *inputs):
    """Run the loop over scripted input; returns the full terminal output."""
    script = iter(inputs)
    out_stream = io.StringIO()

    def read():
        item = next(script)
        if isinstance(item, BaseException):
            raise item
        return item

    run(mgr, Console(read, out_stream))
    return out_stream.getvalue()


def test_repl_quit(mgr):
    assert drive(mgr, "", "quit") == f"{GREETING}\n{PROMPT}{PROMPT}Bye.\n"


def test_repl_ctrl_d_exits(mgr):
    assert drive(mgr, EOFError()) == f"{GREETING}\n{PROMPT}\nBye.\n"


def test_repl_ctrl_c_clears_line_and_continues(mgr):
    output = drive(mgr, KeyboardInterrupt(), "quit")
    assert output == f"{GREETING}\n{PROMPT}\n{PROMPT}Bye.\n"


def test_repl_survives_bad_input(mgr):
    bad_bytes = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
    output = drive(mgr, bad_bytes, "nonsense", "add 99:99", "exit")
    assert output.count(PROMPT) == 4
    assert output.endswith("Bye.\n")
