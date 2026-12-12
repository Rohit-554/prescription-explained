from datetime import date, datetime, time

from prescription_explained.config import load_settings
from prescription_explained.models import FieldConfidence, MedicineRecord
from prescription_explained.schedule import build_schedule, to_ics

SURE = FieldConfidence(name=1, dose=1, timing=1, duration=1)


def rec(**kw):
    return MedicineRecord(name_as_written="x", confidence=SURE, **kw)


def test_two_medicines_follow_the_spec_example():
    items, sos = build_schedule(
        [
            ("Dolo 650", rec(morning=1, night=1, duration_days=5, food="after")),
            ("Levocet 5", rec(night=1, duration_days=3)),
        ],
        load_settings({}),
    )
    assert [(i.medicine, i.slot, i.at, i.days) for i in items] == [
        ("Dolo 650", "morning", time(8), 5),
        ("Dolo 650", "night", time(21), 5),
        ("Levocet 5", "night", time(21), 3),
    ]
    assert sos == []


def test_as_needed_is_not_timed_and_qid_spreads_the_afternoon():
    items, sos = build_schedule(
        [("Combiflam", rec(as_needed=True)), ("Syp X", rec(morning=1, afternoon=2, night=1))],
        load_settings({"AFTERNOON_TIME": "13:00"}),
    )
    assert sos == ["Combiflam"]
    assert [i.at for i in items] == [time(8), time(13), time(16), time(21)]


def test_calendar_repeats_daily_with_a_count_and_reminder():
    items, _ = build_schedule(
        [("Dolo 650, 1 tablet", rec(morning=1, duration_days=5, dose="1 tablet", food="after")),
         ("Telma 40", rec(morning=1))],
        load_settings({}),
    )  # fmt: skip
    ics = to_ics(items, date(2026, 12, 13), stamp=datetime(2026, 12, 12, 10))
    assert ics.count("BEGIN:VEVENT") == 2
    assert "DTSTART:20261213T080000" in ics
    assert "RRULE:FREQ=DAILY;COUNT=5" in ics
    assert "RRULE:FREQ=DAILY\r\n" in ics  # ongoing medicine, no end
    assert "SUMMARY:Take Dolo 650\\, 1 tablet" in ics
    assert "DESCRIPTION:1 tablet\\, after food" in ics
    assert "TRIGGER:PT0M" in ics
    assert ics.endswith("END:VCALENDAR\r\n")
