from datetime import datetime, time

import pytest

from alarm_cli.models import AlarmError
from alarm_cli.schedule import (
    ALL_DAYS,
    WEEKDAYS,
    WEEKENDS,
    format_repeat,
    next_occurrence,
    parse_repeat,
    parse_time,
)

# 2026-12-11 is a Friday, 2026-12-12 a Saturday, 2026-12-14 a Monday.
FRI_NOON = datetime(2026, 12, 11, 12, 0)
SAT_10AM = datetime(2026, 12, 12, 10, 0)


# --- parse_time (FR-1) -------------------------------------------------------

@pytest.mark.parametrize(
    "text, expected",
    [
        ("7:30", time(7, 30)),
        ("07:30", time(7, 30)),
        ("19:45", time(19, 45)),
        ("0:00", time(0, 0)),
        ("23:59", time(23, 59)),
        (" 08:05 ", time(8, 5)),
    ],
)
def test_parse_time_valid(text, expected):
    assert parse_time(text) == expected


@pytest.mark.parametrize(
    "text", ["24:00", "12:60", "7", "7:3", "07:300", "ab:cd", "", "7.30", "-1:00", "7:30pm"]
)
def test_parse_time_invalid(text):
    with pytest.raises(AlarmError, match="Invalid time"):
        parse_time(text)


# --- parse_repeat / format_repeat (FR-R1) ------------------------------------

@pytest.mark.parametrize(
    "text, expected",
    [
        ("daily", ALL_DAYS),
        ("weekdays", WEEKDAYS),
        ("weekends", WEEKENDS),
        ("DAILY", ALL_DAYS),
        ("mon,wed,fri", frozenset({0, 2, 4})),
        ("Sun", frozenset({6})),
        ("fri,mon,fri", frozenset({0, 4})),
    ],
)
def test_parse_repeat_valid(text, expected):
    assert parse_repeat(text) == expected


@pytest.mark.parametrize(
    "text", ["monday", "mon, wed", "mon,,wed", "mon,", ",mon", "hourly", "xyz"]
)
def test_parse_repeat_invalid(text):
    with pytest.raises(AlarmError, match="Invalid repeat pattern"):
        parse_repeat(text)


def test_parse_repeat_empty():
    with pytest.raises(AlarmError, match="Missing repeat pattern"):
        parse_repeat("")


@pytest.mark.parametrize(
    "days, expected",
    [
        (None, "once"),
        (ALL_DAYS, "daily"),
        (WEEKDAYS, "weekdays"),
        (WEEKENDS, "weekends"),
        (frozenset({4, 0, 2}), "mon,wed,fri"),
        (frozenset({0, 1, 2, 3, 4, 5}), "mon,tue,wed,thu,fri,sat"),
    ],
)
def test_format_repeat(days, expected):
    assert format_repeat(days) == expected


@pytest.mark.parametrize("text", ["daily", "weekdays", "weekends", "tue,thu", "sat"])
def test_format_repeat_round_trips(text):
    assert format_repeat(parse_repeat(text)) == text


# --- next_occurrence: one-time (FR-2) ----------------------------------------

def test_one_time_later_today():
    assert next_occurrence(time(14, 5), None, FRI_NOON) == datetime(2026, 12, 11, 14, 5)


def test_one_time_already_passed_rolls_to_tomorrow():
    assert next_occurrence(time(7, 30), None, FRI_NOON) == datetime(2026, 12, 12, 7, 30)


def test_one_time_exactly_now_rolls_to_tomorrow():
    assert next_occurrence(time(12, 0), None, FRI_NOON) == datetime(2026, 12, 12, 12, 0)


def test_one_time_earlier_in_same_minute_rolls_to_tomorrow():
    after = datetime(2026, 12, 11, 12, 0, 30)
    assert next_occurrence(time(12, 0), None, after) == datetime(2026, 12, 12, 12, 0)


def test_one_time_across_month_and_year_end():
    after = datetime(2026, 12, 31, 23, 0)
    assert next_occurrence(time(6, 0), None, after) == datetime(2027, 1, 1, 6, 0)


# --- next_occurrence: recurring (FR-R2) --------------------------------------

def test_daily_later_today():
    assert next_occurrence(time(18, 0), ALL_DAYS, FRI_NOON) == datetime(2026, 12, 11, 18, 0)


def test_daily_passed_today_rolls_to_tomorrow():
    assert next_occurrence(time(9, 0), ALL_DAYS, FRI_NOON) == datetime(2026, 12, 12, 9, 0)


def test_weekdays_on_saturday_goes_to_monday():
    # The spec's own example: weekdays 09:00, set at 10:00 on Saturday.
    assert next_occurrence(time(9, 0), WEEKDAYS, SAT_10AM) == datetime(2026, 12, 14, 9, 0)


def test_weekdays_friday_passed_skips_weekend():
    assert next_occurrence(time(9, 0), WEEKDAYS, FRI_NOON) == datetime(2026, 12, 14, 9, 0)


def test_weekends_on_friday_goes_to_saturday():
    assert next_occurrence(time(9, 0), WEEKENDS, FRI_NOON) == datetime(2026, 12, 12, 9, 0)


def test_weekends_sunday_passed_goes_to_next_saturday():
    sun_noon = datetime(2026, 12, 13, 12, 0)
    assert next_occurrence(time(9, 0), WEEKENDS, sun_noon) == datetime(2026, 12, 19, 9, 0)


def test_single_day_already_passed_today_goes_a_full_week_ahead():
    fri = frozenset({4})
    assert next_occurrence(time(9, 0), fri, FRI_NOON) == datetime(2026, 12, 18, 9, 0)


def test_custom_days_across_week_end():
    mon_wed = frozenset({0, 2})
    assert next_occurrence(time(9, 0), mon_wed, FRI_NOON) == datetime(2026, 12, 14, 9, 0)


def test_empty_day_set_is_rejected():
    with pytest.raises(ValueError):
        next_occurrence(time(9, 0), frozenset(), FRI_NOON)


# --- next_occurrence: daylight saving (FR-R5) --------------------------------

def test_daily_keeps_wall_clock_time_across_dst_changes():
    # US clocks change on 2026-03-08 (spring forward) and 2026-11-01 (fall back).
    cases = [
        (datetime(2026, 3, 7, 8, 0), datetime(2026, 3, 8, 7, 0)),
        (datetime(2026, 10, 31, 8, 0), datetime(2026, 11, 1, 7, 0)),
    ]
    for after, expected in cases:
        assert next_occurrence(time(7, 0), ALL_DAYS, after) == expected
