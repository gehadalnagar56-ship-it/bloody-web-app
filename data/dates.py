"""Reading the dates the database keeps as text. Owner: the data part.

SQLite stores ``CURRENT_TIMESTAMP`` as ``2026-12-18 17:07:00`` and PostgreSQL
stores ``CURRENT_TIMESTAMP::text`` as ``2026-12-18 17:07:00.123456+00``, so the
same column reads back differently depending on where the project runs. These
helpers accept both shapes and give back a plain Python value, which is why the
date arithmetic in the project happens here and not in SQL.
"""
import re
from datetime import date, datetime, timezone

_DATE_ONLY = "%Y-%m-%d"
_DATE_TIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%dT%H:%M:%S.%f",
)

_SHORT_UTC_OFFSET = re.compile(r"([+-]\d{2})$")


def parse_timestamp(value):
    """A naive UTC datetime, or None when the value is not a date at all."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    else:
        text = str(value).strip()
        if not text:
            return None
        # PostgreSQL writes "+00" where fromisoformat wants "+00:00".
        candidate = _SHORT_UTC_OFFSET.sub(r"\1:00", text)
        if candidate.endswith("Z"):
            candidate = candidate[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            parsed = None
            for date_time_format in _DATE_TIME_FORMATS:
                try:
                    parsed = datetime.strptime(text, date_time_format)
                except ValueError:
                    continue
                break
            if parsed is None:
                return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def parse_date(value):
    """A plain date, or None when the value is not a date at all."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, _DATE_ONLY).date()
    except ValueError:
        parsed = parse_timestamp(text)
        return None if parsed is None else parsed.date()


def today():
    """Today in UTC, which is the clock the database timestamps use."""
    return datetime.now(timezone.utc).date()
