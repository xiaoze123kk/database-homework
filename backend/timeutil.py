"""时间处理工具。

系统所有业务时间均以企业所在时区（北京时间，UTC+8，无夏令时）为准。
数据库中会议时间保存为本地无时区 ISO 字符串；实际发生时间保存为 UTC ISO 字符串。
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone

from .errors import validation_error

COMPANY_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")
MEETING_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"
MIN_BUSINESS_YEAR = 2000
MAX_BUSINESS_YEAR = 2100

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_local() -> datetime:
    """当前北京时间（naive，精确到秒，便于与数据库会议时间比较）。"""
    return datetime.now(COMPANY_TZ).replace(tzinfo=None, microsecond=0)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_from_local(dt: datetime) -> str:
    """把北京时间转为 UTC ISO 字符串（用于实际签到时间等）。"""
    aware = dt.replace(tzinfo=COMPANY_TZ) if dt.tzinfo is None else dt.astimezone(COMPANY_TZ)
    return aware.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_local_str(dt: datetime) -> str:
    return dt.strftime(MEETING_TIME_FORMAT)


def parse_local_datetime(value: object, field_label: str = "时间") -> datetime:
    """解析前端提交的会议时间并统一为北京时间 naive datetime。

    支持 `YYYY-MM-DDTHH:mm`、`YYYY-MM-DDTHH:mm:ss`、带时区偏移的 ISO 时间，
    以及用空格分隔日期和时间的写法。
    """
    if not isinstance(value, str) or not value.strip():
        raise validation_error(f"{field_label}不能为空")
    raw = value.strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise validation_error(f"{field_label}格式不正确") from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(COMPANY_TZ).replace(tzinfo=None)
    parsed = parsed.replace(microsecond=0)
    if not (MIN_BUSINESS_YEAR <= parsed.year <= MAX_BUSINESS_YEAR):
        raise validation_error(
            f"{field_label}需在 {MIN_BUSINESS_YEAR}–{MAX_BUSINESS_YEAR} 年之间"
        )
    return parsed


def parse_date(value: str, field_label: str = "日期") -> date:
    if not _DATE_RE.match(value):
        raise validation_error(f"{field_label}格式应为 YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise validation_error(f"{field_label}不是有效日期") from exc
    if not (MIN_BUSINESS_YEAR <= parsed.year <= MAX_BUSINESS_YEAR):
        raise validation_error(
            f"{field_label}需在 {MIN_BUSINESS_YEAR}–{MAX_BUSINESS_YEAR} 年之间"
        )
    return parsed


def day_start_str(d: date) -> str:
    return to_local_str(datetime.combine(d, time.min))


def day_after_start_str(d: date) -> str:
    return to_local_str(datetime.combine(d + timedelta(days=1), time.min))


def state_for(start_time: str, end_time: str, status: str, now: datetime) -> str:
    """派生会议展示状态：cancelled / ongoing / ended / upcoming。"""
    if status == "cancelled":
        return "cancelled"
    now_s = to_local_str(now)
    if now_s < start_time:
        return "upcoming"
    if now_s < end_time:
        return "ongoing"
    return "ended"
