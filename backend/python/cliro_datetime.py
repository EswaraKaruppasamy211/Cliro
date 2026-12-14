from __future__ import annotations

from datetime import datetime
import re


_TIME_QUERY = re.compile(
    r"(?:"
    r"what(?:'s| is)\s+(?:the\s+)?(?:current\s+)?time(?:\s+now)?"
    r"|what\s+time(?:\s+is\s+it)?(?:\s+now)?"
    r"|(?:tell me|give me|show me)\s+(?:the\s+)?(?:current\s+)?time(?:\s+now)?"
    r"|current time"
    r"|time now"
    r"|time"
    r")[?.!\s]*",
    re.IGNORECASE,
)
_DATE_QUERY = re.compile(
    r"(?:"
    r"what(?:'s| is)\s+(?:(?:the\s+)?(?:current\s+)?date(?:\s+today)?|today'?s date|today)"
    r"|what\s+date\s+is\s+it"
    r"|(?:tell me|give me|show me)\s+(?:the\s+)?(?:current\s+)?(?:today'?s\s+)?date"
    r"|date today"
    r"|today'?s date"
    r"|what day is it(?: today)?"
    r"|date"
    r")[?.!\s]*",
    re.IGNORECASE,
)
_COMBINED_QUERY = re.compile(
    r"\b(?:time\s*(?:and|&)\s+(?:the\s+)?(?:date|day)|"
    r"(?:date|day)\s*(?:and|&)\s+(?:the\s+)?time)\b",
    re.IGNORECASE,
)
_DATE_AND_DAY_QUERY = re.compile(
    r"\bdate\s*(?:and|&)\s+(?:the\s+)?day\b|\bday\s*(?:and|&)\s+(?:the\s+)?date\b",
    re.IGNORECASE,
)


def _timezone_label(value: datetime) -> str:
    name = value.tzname() or "local time"
    offset = value.utcoffset()
    if offset is None:
        return name

    total_minutes = int(offset.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    hours, minutes = divmod(abs(total_minutes), 60)
    return f"{name}, UTC{sign}{hours:02d}:{minutes:02d}"


def answer_local_datetime(prompt: str, now: datetime | None = None) -> str | None:
    """Return an exact machine-local date/time answer when the prompt asks for one."""
    normalized = prompt.strip()
    if not normalized:
        return None

    asks_combined = bool(_COMBINED_QUERY.search(normalized))
    asks_time = asks_combined or bool(_TIME_QUERY.fullmatch(normalized))
    asks_date = asks_combined or bool(_DATE_AND_DAY_QUERY.search(normalized)) or bool(_DATE_QUERY.fullmatch(normalized))
    if not asks_time and not asks_date:
        return None

    current = now or datetime.now().astimezone()
    weekday = current.strftime("%A")
    month = current.strftime("%B")
    date_text = f"{weekday}, {month} {current.day}, {current.year}"
    timezone = _timezone_label(current)

    if asks_time and asks_date:
        time_text = current.strftime("%I:%M %p").lstrip("0")
        return f"It is {time_text} ({timezone}) on {date_text}."
    if asks_time:
        time_text = current.strftime("%I:%M %p").lstrip("0")
        return f"It is {time_text} ({timezone})."
    return f"Today is {date_text} ({timezone})."
