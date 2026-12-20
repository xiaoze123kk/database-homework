"""服务层公共校验工具。"""

from __future__ import annotations

from typing import Any, Iterable

from ..errors import forbidden, validation_error


def require_object(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise validation_error("请求体必须为 JSON 对象")
    return data


def get_text(
    data: dict[str, Any],
    key: str,
    label: str,
    *,
    required: bool = False,
    default: str = "",
    min_len: int = 0,
    max_len: int = 255,
) -> str:
    value = data.get(key, default)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise validation_error(f"{label}格式不正确")
    value = value.strip()
    if required and not value:
        raise validation_error(f"{label}不能为空")
    if len(value) < min_len:
        raise validation_error(f"{label}至少需要 {min_len} 个字符")
    if len(value) > max_len:
        raise validation_error(f"{label}不能超过 {max_len} 个字符")
    return value


def parse_int_value(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise validation_error(f"{label}必须为整数")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        raw = value.strip()
        if raw and (raw.isdigit() or (raw.startswith("-") and raw[1:].isdigit())):
            return int(raw)
    raise validation_error(f"{label}必须为整数")


def get_int(
    data: dict[str, Any],
    key: str,
    label: str,
    *,
    required: bool = True,
    default: int | None = None,
    min_value: int | None = None,
    max_value: int | None = None,
) -> int | None:
    value = data.get(key)
    if value is None or value == "":
        if required:
            raise validation_error(f"{label}不能为空")
        return default
    parsed = parse_int_value(value, label)
    if min_value is not None and parsed < min_value:
        raise validation_error(f"{label}不能小于 {min_value}")
    if max_value is not None and parsed > max_value:
        raise validation_error(f"{label}不能大于 {max_value}")
    return parsed


def get_bool(data: dict[str, Any], key: str, *, default: bool = False) -> bool:
    value = data.get(key, default)
    if isinstance(value, bool):
        return value
    if value in (0, 1):
        return bool(value)
    raise validation_error("开关字段格式不正确")


def get_id_list(data: dict[str, Any], key: str, label: str, *, max_items: int = 500) -> list[int]:
    value = data.get(key, [])
    if value is None:
        return []
    if not isinstance(value, list):
        raise validation_error(f"{label}必须为数组")
    if len(value) > max_items:
        raise validation_error(f"{label}一次最多选择 {max_items} 项")
    result: list[int] = []
    seen: set[int] = set()
    for item in value:
        parsed = parse_int_value(item, label)
        if parsed <= 0:
            raise validation_error(f"{label}包含无效编号")
        if parsed not in seen:
            seen.add(parsed)
            result.append(parsed)
    return result


def require_admin(actor: dict[str, Any]) -> None:
    if actor.get("role") != "admin":
        raise forbidden("仅系统管理员可以执行此操作")


def placeholders(count: int) -> str:
    return ",".join("?" for _ in range(count))


def like_pattern(keyword: str) -> str:
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def unique_in_order(items: Iterable[int]) -> list[int]:
    result: list[int] = []
    seen: set[int] = set()
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
