import threading
from datetime import datetime, time, timedelta

import pytest

from alarm_cli.manager import AlarmManager
from alarm_cli.models import AlarmError, AlarmStatus
from alarm_cli.schedule import ALL_DAYS, WEEKDAYS

# 2026-12-11 is a Friday.
START = datetime(2026, 12, 11, 12, 0)
SECOND = timedelta(seconds=1)


class FakeClock:
    def __init__(self, now: datetime = START) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def set(self, now: datetime) -> datetime:
        self.now = now
        return now

    def advance(self, delta: timedelta) -> datetime:
        self.now += delta
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def rang():
    return []


@pytest.fixture
def mgr(clock, rang):
    return AlarmManager(clock=clock, notifier=rang.append)


def status_of(mgr, alarm_id):
    return {a.id: a.status for a in mgr.list()}.get(alarm_id)


# --- add (FR-1..FR-5, FR-R2) -------------------------------------------------

def test_add_schedules_later_today(mgr):
    a = mgr.add(time(14, 5), "Standup")
    assert a.fire_at == datetime(2026, 12, 11, 14, 5)
    assert a.status is AlarmStatus.SCHEDULED
    assert a.label == "Standup"
    assert not a.is_recurring


def test_add_passed_time_schedules_tomorrow(mgr):
    assert mgr.add(time(7, 30)).fire_at == datetime(2026, 12, 12, 7, 30)


def test_ids_start_at_1_and_increment(mgr):
    assert [mgr.add(time(13, 0)).id for _ in range(3)] == [1, 2, 3]


def test_ids_are_never_reused(mgr):
    mgr.add(time(13, 0))
    second = mgr.add(time(13, 0))
    mgr.delete(second.id)
    assert mgr.add(time(13, 0)).id == 3


def test_label_is_optional_and_normalized(mgr):
    assert mgr.add(time(13, 0)).label is None
    assert mgr.add(time(13, 0), "   ").label is None
    assert mgr.add(time(13, 0), "  Tea  ").label == "Tea"


def test_display_label(mgr):
    assert mgr.add(time(13, 0)).display_label == "(no label)"
    assert mgr.add(time(13, 0), "Tea").display_label == "Tea"


def test_add_recurring_first_occurrence(mgr, clock):
    clock.set(datetime(2026, 12, 12, 10, 0))  # Saturday
    a = mgr.add(time(9, 0), "Gym", repeat=WEEKDAYS)
    assert a.is_recurring
    assert a.fire_at == datetime(2026, 12, 14, 9, 0)  # Monday


def test_add_with_empty_repeat_is_rejected(mgr):
    with pytest.raises(AlarmError):
        mgr.add(time(9, 0), repeat=frozenset())
    assert mgr.list() == []


def test_returned_alarm_is_a_copy(mgr):
    a = mgr.add(time(13, 0), "Tea")
    a.label = "changed"
    a.status = AlarmStatus.RINGING
    stored = mgr.list()[0]
    assert stored.label == "Tea"
    assert stored.status is AlarmStatus.SCHEDULED


# --- list --------------------------------------------------------------------

def test_list_sorted_by_fire_time_then_id(mgr):
    mgr.add(time(9, 0))    # #1 tomorrow
    mgr.add(time(15, 0))   # #2 today
    mgr.add(time(13, 0))   # #3 today
    mgr.add(time(13, 0))   # #4 today, same time as #3
    assert [a.id for a in mgr.list()] == [3, 4, 2, 1]


def test_list_empty(mgr):
    assert mgr.list() == []


# --- delete (FR-14) ----------------------------------------------------------

def test_delete_removes_alarm(mgr):
    a = mgr.add(time(13, 0))
    assert mgr.delete(a.id).id == a.id
    assert mgr.list() == []


def test_delete_recurring_removes_it(mgr):
    a = mgr.add(time(13, 0), repeat=ALL_DAYS)
    mgr.delete(a.id)
    assert mgr.list() == []


def test_delete_unknown_id(mgr):
    with pytest.raises(AlarmError, match="No alarm with ID 99"):
        mgr.delete(99)


def test_delete_ringing_alarm_is_refused(mgr, clock):
    a = mgr.add(time(12, 1))
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    with pytest.raises(AlarmError, match="dismiss 1"):
        mgr.delete(a.id)
    assert status_of(mgr, a.id) is AlarmStatus.RINGING


# --- tick: firing (FR-4, FR-7, FR-8) -----------------------------------------

def test_not_due_does_not_ring(mgr, rang):
    mgr.add(time(12, 1))
    assert mgr.tick(datetime(2026, 12, 11, 12, 0, 59)) == []
    assert rang == []


def test_fires_when_due(mgr, rang):
    a = mgr.add(time(12, 1), "Tea")
    fired = mgr.tick(datetime(2026, 12, 11, 12, 1))
    assert [f.id for f in fired] == [a.id]
    assert fired[0].status is AlarmStatus.RINGING
    assert [r.id for r in rang] == [a.id]
    assert status_of(mgr, a.id) is AlarmStatus.RINGING


def test_tick_uses_clock_when_now_omitted(mgr, clock, rang):
    mgr.add(time(12, 1))
    clock.set(datetime(2026, 12, 11, 12, 1))
    assert len(mgr.tick()) == 1


def test_alarms_at_same_time_each_ring(mgr, rang):
    mgr.add(time(12, 1), "A")
    mgr.add(time(12, 1), "B")
    mgr.tick(datetime(2026, 12, 11, 12, 1))
    assert sorted(r.label for r in rang) == ["A", "B"]


def test_missed_alarm_fires_late_after_sleep(mgr, rang):
    mgr.add(time(12, 1))
    # Machine slept for three hours past the alarm time.
    fired = mgr.tick(datetime(2026, 12, 11, 15, 0))
    assert len(fired) == 1


def test_wall_clock_jump_over_nonexistent_time_still_fires():
    # Spring forward: 02:30 never exists on the wall clock; the clock jumps
    # 01:59 -> 03:00. The alarm fires at the first tick past it.
    clock_mgr = AlarmManager(clock=lambda: datetime(2026, 3, 8, 1, 0))
    clock_mgr.add(time(2, 30), repeat=ALL_DAYS)
    assert clock_mgr.tick(datetime(2026, 3, 8, 1, 59, 59)) == []
    assert len(clock_mgr.tick(datetime(2026, 3, 8, 3, 0))) == 1


# --- tick: repeated ringing (FR-10) ------------------------------------------

def test_ringing_alarm_rerings_every_interval(mgr, rang):
    mgr.add(time(12, 1))
    t0 = datetime(2026, 12, 11, 12, 1)
    mgr.tick(t0)
    mgr.tick(t0 + 2 * SECOND)  # too soon
    mgr.tick(t0 + 4.9 * SECOND)  # too soon
    assert len(rang) == 1
    mgr.tick(t0 + 5 * SECOND)
    assert len(rang) == 2
    mgr.tick(t0 + 7 * SECOND)  # too soon after the 2nd ring
    mgr.tick(t0 + 10 * SECOND)
    assert len(rang) == 3


def test_custom_ring_interval(clock, rang):
    m = AlarmManager(clock=clock, notifier=rang.append, ring_interval=timedelta(seconds=2))
    m.add(time(12, 1))
    t0 = datetime(2026, 12, 11, 12, 1)
    m.tick(t0)
    m.tick(t0 + 2 * SECOND)
    assert len(rang) == 2


def test_rings_until_dismissed(mgr, rang):
    mgr.add(time(12, 1))
    t0 = datetime(2026, 12, 11, 12, 1)
    for i in range(0, 60, 5):
        mgr.tick(t0 + i * SECOND)
    assert len(rang) == 12


def test_works_without_notifier(clock):
    m = AlarmManager(clock=clock)
    m.add(time(12, 1))
    assert len(m.tick(datetime(2026, 12, 11, 12, 1))) == 1


def test_notifier_may_call_back_into_manager(clock):
    # The notifier runs outside the lock, so this must not deadlock.
    seen = []
    m = AlarmManager(clock=clock, notifier=lambda a: seen.append(m.list()))
    m.add(time(12, 1))
    m.tick(datetime(2026, 12, 11, 12, 1))
    assert len(seen) == 1


# --- dismiss: one-time (FR-6, FR-12) -----------------------------------------

def test_dismiss_one_time_removes_it(mgr, clock):
    a = mgr.add(time(12, 1))
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    dismissed = mgr.dismiss(a.id)
    assert [d.id for d in dismissed] == [a.id]
    assert mgr.list() == []


def test_dismissed_alarm_stops_ringing(mgr, clock, rang):
    a = mgr.add(time(12, 1))
    t0 = clock.set(datetime(2026, 12, 11, 12, 1))
    mgr.tick(t0)
    mgr.dismiss(a.id)
    mgr.tick(t0 + 10 * SECOND)
    assert len(rang) == 1


def test_dismiss_all_stops_every_ringing_alarm(mgr, clock):
    mgr.add(time(12, 1), "A")
    mgr.add(time(12, 1), "B")
    later = mgr.add(time(18, 0), "Later")
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    dismissed = mgr.dismiss()
    assert sorted(d.label for d in dismissed) == ["A", "B"]
    assert [a.id for a in mgr.list()] == [later.id]


def test_dismiss_by_id_leaves_others_ringing(mgr, clock):
    a = mgr.add(time(12, 1))
    b = mgr.add(time(12, 1))
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    mgr.dismiss(a.id)
    assert status_of(mgr, b.id) is AlarmStatus.RINGING


def test_dismiss_all_with_nothing_ringing(mgr):
    mgr.add(time(13, 0))
    with pytest.raises(AlarmError, match="No alarms are ringing"):
        mgr.dismiss()


def test_dismiss_scheduled_alarm_is_refused(mgr):
    a = mgr.add(time(13, 0))
    with pytest.raises(AlarmError, match="not ringing"):
        mgr.dismiss(a.id)
    assert status_of(mgr, a.id) is AlarmStatus.SCHEDULED


def test_dismiss_unknown_id(mgr):
    with pytest.raises(AlarmError, match="No alarm with ID 7"):
        mgr.dismiss(7)


# --- dismiss: recurring (FR-R3, FR-R4) ---------------------------------------

def test_dismiss_recurring_reschedules_next_occurrence(mgr, clock):
    a = mgr.add(time(12, 1), "Daily", repeat=ALL_DAYS)
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    clock.advance(30 * SECOND)
    [d] = mgr.dismiss(a.id)
    assert d.status is AlarmStatus.SCHEDULED
    assert d.fire_at == datetime(2026, 12, 12, 12, 1)
    assert d.last_rang_at is None
    [stored] = mgr.list()
    assert (stored.id, stored.fire_at) == (a.id, datetime(2026, 12, 12, 12, 1))


def test_recurring_rings_again_on_next_occurrence(mgr, clock, rang):
    a = mgr.add(time(12, 1), repeat=ALL_DAYS)
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    mgr.dismiss(a.id)
    mgr.tick(clock.set(datetime(2026, 12, 12, 12, 0, 59)))
    assert len(rang) == 1
    mgr.tick(clock.set(datetime(2026, 12, 12, 12, 1)))
    assert len(rang) == 2
    assert status_of(mgr, a.id) is AlarmStatus.RINGING


def test_dismiss_weekdays_on_friday_reschedules_monday(mgr, clock):
    a = mgr.add(time(12, 1), repeat=WEEKDAYS)
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))  # Friday
    [d] = mgr.dismiss(a.id)
    assert d.fire_at == datetime(2026, 12, 14, 12, 1)  # Monday


def test_missed_occurrences_ring_once_then_skip_to_future(mgr, clock, rang):
    a = mgr.add(time(12, 1), repeat=ALL_DAYS)
    # Asleep from Friday 12:00 to Monday 08:00: Fri, Sat, Sun 12:01 all missed.
    monday_8am = clock.set(datetime(2026, 12, 14, 8, 0))
    mgr.tick(monday_8am)
    assert len(rang) == 1
    [d] = mgr.dismiss(a.id)
    assert d.fire_at == datetime(2026, 12, 14, 12, 1)  # later today, not a backlog
    mgr.tick(monday_8am + SECOND)
    assert len(rang) == 1


def test_unattended_ringing_past_next_occurrence_skips_it(mgr, clock):
    # Rings Friday 12:01 and is not dismissed until Saturday 13:00, after
    # Saturday's 12:01 occurrence: next is Sunday, later than both the old
    # fire time and now.
    a = mgr.add(time(12, 1), repeat=ALL_DAYS)
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    clock.set(datetime(2026, 12, 12, 13, 0))
    [d] = mgr.dismiss(a.id)
    assert d.fire_at == datetime(2026, 12, 13, 12, 1)


def test_recurring_stays_until_deleted(mgr, clock):
    a = mgr.add(time(12, 1), repeat=ALL_DAYS)
    for day in range(11, 16):
        mgr.tick(clock.set(datetime(2026, 12, day, 12, 1)))
        mgr.dismiss(a.id)
        assert [x.id for x in mgr.list()] == [a.id]
    mgr.delete(a.id)
    assert mgr.list() == []


def test_dismiss_all_handles_mixed_one_time_and_recurring(mgr, clock):
    once = mgr.add(time(12, 1), "once")
    daily = mgr.add(time(12, 1), "daily", repeat=ALL_DAYS)
    mgr.tick(clock.set(datetime(2026, 12, 11, 12, 1)))
    mgr.dismiss()
    remaining = mgr.list()
    assert [a.id for a in remaining] == [daily.id]
    assert remaining[0].status is AlarmStatus.SCHEDULED
    assert once.id not in {a.id for a in remaining}


# --- thread safety -----------------------------------------------------------

def test_concurrent_adds_get_unique_ids(clock):
    m = AlarmManager(clock=clock)
    ids = []
    lock = threading.Lock()

    def worker():
        for _ in range(200):
            a = m.add(time(13, 0))
            with lock:
                ids.append(a.id)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(ids) == list(range(1, 1601))
    assert len(m.list()) == 1600
