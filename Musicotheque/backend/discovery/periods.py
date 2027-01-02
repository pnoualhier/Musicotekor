"""Periods shared by the statistics, the history and the exports, so that they always agree.

Dates are stored in UTC; a day, a week or a month is the one the user lives, in the computer's time zone.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

PERIODS = ("day", "week", "month", "year", "all", "custom")
MAX_BUCKETS = 92
_FORMATS = {"hour": "%Y-%m-%dT%H", "day": "%Y-%m-%d", "month": "%Y-%m", "year": "%Y"}


class PeriodError(ValueError):
    """The requested dates make no sense; the message is shown to the user."""


@dataclass(frozen=True)
class Period:
    name: str
    start: datetime | None  # UTC, included
    end: datetime | None  # UTC, excluded


def local_midnight(day: date) -> datetime:
    return datetime.combine(day, time()).astimezone().astimezone(timezone.utc)


def resolve(name: str | None, start: date | None = None, end: date | None = None, *, now: datetime | None = None) -> Period:
    """« week » is today and the six days before; « year » this month and the eleven before."""
    name = name or "all"
    if name == "custom":
        if start is None and end is None:
            raise PeriodError("Indiquez au moins une date pour la période personnalisée.")
        if start and end and start > end:
            raise PeriodError("La date de début est après la date de fin.")
        try:
            return Period(name, local_midnight(start) if start else None, local_midnight(end + timedelta(days=1)) if end else None)
        except (OverflowError, ValueError, OSError) as exc:
            raise PeriodError("Cette date ne peut pas être utilisée.") from exc
    current = (now or datetime.now(timezone.utc)).astimezone()
    today = current.date()
    if name == "day":
        hour = current.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        return Period(name, hour - timedelta(hours=23), None)
    if name == "week":
        return Period(name, local_midnight(today - timedelta(days=6)), None)
    if name == "month":
        return Period(name, local_midnight(today - timedelta(days=29)), None)
    if name == "year":
        months = today.year * 12 + today.month - 12
        return Period(name, local_midnight(date(months // 12, months % 12 + 1, 1)), None)
    return Period("all", None, None)


def bucket_unit(first: datetime, last: datetime) -> str:
    """Step of the activity chart: as fine as possible while staying readable."""
    days = (last - first).total_seconds() / 86400
    if days <= 2:
        return "hour"
    if days <= MAX_BUCKETS:
        return "day"
    return "month" if days <= 31 * 60 else "year"


def bucket_format(unit: str) -> str:
    return _FORMATS[unit]


def bucket_names(first: datetime, last: datetime, unit: str) -> list[str]:
    """Every step from ``first`` to ``last``, those without any listen included: a gap must be seen as a gap."""
    fmt = _FORMATS[unit]
    if unit == "hour":
        names, moment = [], first
        while moment <= last:
            names.append(moment.astimezone().strftime(fmt))
            moment += timedelta(hours=1)
        names.append(last.astimezone().strftime(fmt))
        return list(dict.fromkeys(names))
    begin, finish = first.astimezone().date(), last.astimezone().date()
    if unit == "day":
        return [(begin + timedelta(days=i)).strftime(fmt) for i in range((finish - begin).days + 1)]
    if unit == "month":
        low, high = begin.year * 12 + begin.month - 1, finish.year * 12 + finish.month - 1
        return [f"{m // 12:04d}-{m % 12 + 1:02d}" for m in range(low, high + 1)]
    return [f"{y:04d}" for y in range(begin.year, finish.year + 1)]
