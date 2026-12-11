import io
import threading
from datetime import datetime, time, timedelta

from alarm_cli.manager import AlarmManager
from alarm_cli.repl import PROMPT, Console, run
from alarm_cli.scheduler import Scheduler

START = datetime(2026, 12, 11, 12, 0)
DUE = START + timedelta(minutes=1)
WAIT = 2  # seconds; only reached if something is broken


class FakeClock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


def ringing_alarms(*labels):
    clock = FakeClock()
    mgr = AlarmManager(clock=clock)
    for label in labels:
        mgr.add(time(12, 1), label)
    clock.now = DUE
    return mgr.tick()


def test_banner_and_bell_away_from_prompt():
    out = io.StringIO()
    Console(out=out).ring(ringing_alarms("Standup"))
    assert out.getvalue() == (
        '\a⏰ ALARM #1 — "Standup" (12:01)'
        " — type 'dismiss 1' or 'dismiss' to stop\n"
    )


def test_ringing_at_prompt_restores_it_once():
    out = io.StringIO()

    def read():
        console.ring(ringing_alarms("Tea", None))
        return "typed"

    console = Console(read, out)
    assert console.prompt() == "typed"
    text = out.getvalue()
    assert text.startswith(f"{PROMPT}\n\a⏰ ALARM #1")
    assert "\a⏰ ALARM #2 — (no label)" in text
    assert text.endswith(f"stop\n{PROMPT}")
    assert text.count(PROMPT) == 2


def test_scheduler_rings_due_alarms_together_and_stops():
    clock = FakeClock()
    mgr = AlarmManager(clock=clock)
    mgr.add(time(12, 1), "a")
    mgr.add(time(12, 1), "b")
    batches, rang = [], threading.Event()

    def ring(alarms):
        batches.append([a.label for a in alarms])
        rang.set()

    scheduler = Scheduler(mgr, ring, interval=0.001)
    scheduler.start()
    clock.now = DUE
    assert rang.wait(WAIT)
    scheduler.stop()
    assert not scheduler.is_alive()
    assert batches == [["a", "b"]]


def test_scheduler_survives_a_failing_ring(capsys):
    clock = FakeClock()
    mgr = AlarmManager(clock=clock, ring_interval=timedelta(0))
    mgr.add(time(12, 1))
    calls, twice = [], threading.Event()

    def ring(alarms):
        calls.append(alarms)
        if len(calls) == 1:
            raise OSError("terminal hiccup")
        twice.set()

    scheduler = Scheduler(mgr, ring, interval=0.001)
    scheduler.start()
    clock.now = DUE
    assert twice.wait(WAIT)
    scheduler.stop()
    assert "terminal hiccup" in capsys.readouterr().err


def test_repl_rings_while_waiting_for_input():
    clock = FakeClock()
    mgr = AlarmManager(clock=clock)
    mgr.add(time(12, 1), "Tea")
    rang = threading.Event()

    class Output(io.StringIO):
        def write(self, text):
            written = super().write(text)
            if "ALARM #1" in text:
                rang.set()
            return written

    out = Output()
    lines = iter(["dismiss", "quit"])

    def read():
        if not rang.is_set():
            clock.now = DUE
            assert rang.wait(WAIT)
        return next(lines)

    run(mgr, Console(read, out), tick_seconds=0.001)
    assert 'Dismissed alarm #1 — "Tea"' in out.getvalue()
    assert mgr.list() == []
    assert not any(t.name == "alarm-scheduler" for t in threading.enumerate())


def test_keeps_ringing_when_clock_is_set_back():
    clock = FakeClock()
    mgr = AlarmManager(clock=clock)
    mgr.add(time(12, 1))
    clock.now = DUE
    assert mgr.tick()
    clock.now = DUE - timedelta(hours=1)
    assert mgr.tick()
    assert not mgr.tick()
