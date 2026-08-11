"""Resolve user-provided Beijing-time windows without guessing AM or PM."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone


BEIJING = timezone(timedelta(hours=8), name="Asia/Shanghai")
TIME_RE = re.compile(
    r"^\s*(?P<period>凌晨|早上|上午|中午|下午|晚上|am|pm)?\s*"
    r"(?P<hour>\d{1,2})(?:(?:\s*[:：.]\s*(?P<minute>\d{1,2}))|"
    r"(?:\s*[点时]\s*(?P<minute_cn>\d{1,2})?))?\s*(?:分)?\s*$",
    re.IGNORECASE,
)


class AmbiguousTimeWindowError(ValueError):
    """Raised when a 1–12 hour value lacks an explicit period."""


@dataclass(frozen=True)
class TimeWindow:
    start: datetime
    end: datetime


def _parse_clock(value: str) -> time:
    match = TIME_RE.match(value)
    if match is None:
        raise ValueError(f"无法识别时间：{value!r}")

    raw_period = (match.group("period") or "").casefold()
    hour = int(match.group("hour"))
    minute = int(match.group("minute") or match.group("minute_cn") or 0)
    if minute > 59 or hour > 23:
        raise ValueError(f"时间超出范围：{value!r}")

    if not raw_period:
        if 1 <= hour <= 12:
            raise AmbiguousTimeWindowError(
                f"时间 {value!r} 可能是上午也可能是下午；必须先向用户确认明确的24小时制时间。"
            )
        return time(hour, minute)

    if hour < 1 or hour > 12:
        raise ValueError(f"带上午/下午标记时小时必须为1到12：{value!r}")

    if raw_period in {"下午", "晚上", "pm"} and hour != 12:
        hour += 12
    elif raw_period in {"凌晨", "早上", "上午", "am"} and hour == 12:
        hour = 0
    elif raw_period == "中午" and hour < 12:
        hour += 12
    return time(hour, minute)


def resolve_time_window(day: date, start_text: str, end_text: str) -> TimeWindow:
    """Return a half-open Beijing-time window after explicit disambiguation."""

    start = datetime.combine(day, _parse_clock(start_text), tzinfo=BEIJING)
    end = datetime.combine(day, _parse_clock(end_text), tzinfo=BEIJING)
    if end <= start:
        raise ValueError("结束时间必须晚于开始时间；跨日范围必须明确提供日期。")
    return TimeWindow(start=start, end=end)
