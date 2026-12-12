"""Builds the daily dose schedule and its calendar file, in plain code.

Times come from the user's settings and the doctor's pattern, never from a model.
"""

from datetime import date, datetime, time, timedelta

from prescription_explained.config import Settings
from prescription_explained.models import MedicineRecord, ScheduleItem, Slot

SLOT_ORDER: tuple[Slot, ...] = ("morning", "afternoon", "night")
EXTRA_DOSE_GAP = timedelta(hours=3)  # a second dose in the same slot, as in QID


def build_schedule(
    medicines: list[tuple[str, MedicineRecord]], settings: Settings
) -> tuple[list[ScheduleItem], list[str]]:
    """Returns timed doses, and the medicines taken only when needed."""
    times = {"morning": settings.morning, "afternoon": settings.afternoon, "night": settings.night}
    items, as_needed = [], []
    for label, rec in medicines:
        if rec.as_needed:
            as_needed.append(label)
            continue
        for slot in SLOT_ORDER:
            for n in range(getattr(rec, slot)):
                at = _add(times[slot], EXTRA_DOSE_GAP * n)
                items.append(
                    ScheduleItem(
                        medicine=label,
                        slot=slot,
                        at=at,
                        amount=rec.dose,
                        food=rec.food,
                        days=rec.duration_days,
                    )
                )
    items.sort(key=lambda i: (i.at, i.medicine))
    return items, as_needed


def _add(t: time, delta: timedelta) -> time:
    return (datetime.combine(date.min, t) + delta).time()


FOOD_TEXT = {"before": "before food", "after": "after food", "with": "with food"}


def to_ics(items: list[ScheduleItem], start: date, stamp: datetime | None = None) -> str:
    """An iCalendar file with one daily repeating event and reminder per dose time."""
    stamp = stamp or datetime.now()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Prescription Explained//Medicine schedule//EN",
        "CALSCALE:GREGORIAN",
    ]
    for n, item in enumerate(items):
        begin = datetime.combine(start, item.at)
        detail = ", ".join(x for x in (item.amount, FOOD_TEXT.get(item.food or "")) if x)
        rule = "FREQ=DAILY" + (f";COUNT={item.days}" if item.days else "")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{stamp:%Y%m%dT%H%M%S}-{n}@prescription-explained",
            f"DTSTAMP:{stamp:%Y%m%dT%H%M%S}",
            f"DTSTART:{begin:%Y%m%dT%H%M%S}",
            f"DTEND:{begin + timedelta(minutes=10):%Y%m%dT%H%M%S}",
            f"RRULE:{rule}",
            f"SUMMARY:{_escape('Take ' + item.medicine)}",
            f"DESCRIPTION:{_escape(detail or 'As prescribed')}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{_escape('Take ' + item.medicine)}",
            "TRIGGER:PT0M",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\;").replace(",", "\\,").replace("\n", "\\n")
