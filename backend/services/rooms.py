"""会议室管理与预约可用性查询。"""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import Any

from ..db import transaction
from ..errors import conflict, not_found, validation_error
from ..timeutil import (
    now_local,
    parse_date,
    parse_local_datetime,
    state_for,
    to_local_str,
    day_after_start_str,
    day_start_str,
    utc_now_iso,
)
from .common import get_bool, get_int, get_text, require_admin, require_object


def _room_payload(payload: dict[str, Any], current: sqlite3.Row | None = None) -> dict[str, Any]:
    name = get_text(payload, "name", "会议室名称", required=current is None, default="", max_len=60)
    if current is not None and "name" not in payload:
        name = current["name"]
    location = get_text(
        payload, "location", "会议室位置", required=current is None, default="", max_len=120
    )
    if current is not None and "location" not in payload:
        location = current["location"]
    capacity = get_int(
        payload,
        "capacity",
        "容纳人数",
        required=current is None,
        default=None if current is None else current["capacity"],
        min_value=1,
        max_value=10000,
    )
    if current is not None and "description" not in payload:
        description = current["description"]
    else:
        description = get_text(payload, "description", "会议室描述", max_len=500)
    if current is not None and "is_active" not in payload:
        is_active = bool(current["is_active"])
    else:
        is_active = get_bool(payload, "is_active", default=True)
    return {
        "name": name,
        "location": location,
        "capacity": capacity,
        "description": description,
        "is_active": is_active,
    }


def _fetch_room(conn: sqlite3.Connection, room_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()


def serialize_room(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data["is_active"] = bool(data.get("is_active", 0))
    return data


def get_room(conn: sqlite3.Connection, room_id: int) -> dict[str, Any]:
    row = _fetch_room(conn, room_id)
    if row is None:
        raise not_found("会议室不存在")
    return serialize_room(row)


def _can_include_inactive(actor: dict[str, Any]) -> bool:
    return actor.get("role") == "admin"


def list_rooms(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    include_inactive: bool = False,
    now: Any = None,
) -> list[dict[str, Any]]:
    current = now or now_local()
    now_s = to_local_str(current)
    sql = """SELECT r.*,
                    (SELECT COUNT(*) FROM meetings m
                      WHERE m.room_id = r.id AND m.status = 'scheduled'
                        AND m.end_time > ?) AS upcoming_count,
                    (SELECT COUNT(*) FROM meetings m
                      WHERE m.room_id = r.id AND m.status = 'scheduled'
                        AND m.start_time <= ? AND m.end_time > ?) AS ongoing_count
             FROM rooms r"""
    params: list[Any] = [now_s, now_s, now_s]
    if not (include_inactive and _can_include_inactive(actor)):
        sql += " WHERE r.is_active = 1"
    sql += " ORDER BY r.is_active DESC, r.id"
    return [serialize_room(row) for row in conn.execute(sql, params).fetchall()]


def create_room(conn: sqlite3.Connection, actor: dict[str, Any], data: Any) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    fields = _room_payload(payload)
    now = utc_now_iso()
    try:
        with transaction(conn, immediate=True):
            cur = conn.execute(
                """INSERT INTO rooms(name, location, capacity, description, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    fields["name"],
                    fields["location"],
                    fields["capacity"],
                    fields["description"],
                    1 if fields["is_active"] else 0,
                    now,
                    now,
                ),
            )
            room_id = int(cur.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise conflict("DUPLICATE_ROOM", "会议室名称已存在") from exc
    return get_room(conn, room_id)


def update_room(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    room_id: int,
    data: Any,
) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    current = _fetch_room(conn, room_id)
    if current is None:
        raise not_found("会议室不存在")
    fields = _room_payload(payload, current)
    try:
        with transaction(conn, immediate=True):
            conn.execute(
                """UPDATE rooms SET name = ?, location = ?, capacity = ?, description = ?,
                                    is_active = ?, updated_at = ? WHERE id = ?""",
                (
                    fields["name"],
                    fields["location"],
                    fields["capacity"],
                    fields["description"],
                    1 if fields["is_active"] else 0,
                    utc_now_iso(),
                    room_id,
                ),
            )
    except sqlite3.IntegrityError as exc:
        raise conflict("DUPLICATE_ROOM", "会议室名称已存在") from exc
    return get_room(conn, room_id)


def room_schedule(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    room_id: int,
    *,
    from_date: str | None = None,
    to_date: str | None = None,
    now: Any = None,
) -> dict[str, Any]:
    room = _fetch_room(conn, room_id)
    if room is None or (not room["is_active"] and not _can_include_inactive(actor)):
        raise not_found("会议室不存在")
    current = now or now_local()
    start_date = parse_date(from_date, "开始日期") if from_date else current.date()
    end_date = parse_date(to_date, "结束日期") if to_date else start_date + timedelta(days=7)
    if end_date < start_date:
        raise validation_error("结束日期不能早于开始日期")
    if (end_date - start_date).days > 366:
        raise validation_error("一次最多查询 366 天的会议室日程")
    rows = conn.execute(
        """SELECT m.id, m.title, m.start_time, m.end_time, m.status,
                  u.name AS organizer_name, m.organizer_id,
                  EXISTS (
                      SELECT 1 FROM meeting_participants mp
                      WHERE mp.meeting_id = m.id AND mp.user_id = :actor_id
                  ) AS actor_participant
           FROM meetings m JOIN users u ON u.id = m.organizer_id
           WHERE m.room_id = :room_id AND m.status = 'scheduled'
             AND m.start_time < :range_end AND m.end_time > :range_start
           ORDER BY m.start_time, m.id""",
        {
            "actor_id": actor["id"],
            "room_id": room_id,
            "range_end": day_after_start_str(end_date),
            "range_start": day_start_str(start_date),
        },
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        visible = (
            actor.get("role") == "admin"
            or item["organizer_id"] == actor["id"]
            or bool(item["actor_participant"])
        )
        item.pop("organizer_id", None)
        item.pop("actor_participant", None)
        if not visible:
            # 会议室占用时段属于排期公开信息，但未受邀会议的标题与组织者不对外展示。
            item["title"] = "内部会议"
            item["organizer_name"] = "其他员工"
            item["restricted"] = True
        else:
            item["restricted"] = False
        item["state"] = state_for(item["start_time"], item["end_time"], item["status"], current)
        items.append(item)
    return {
        "room": serialize_room(room),
        "range": {"from": start_date.isoformat(), "to": end_date.isoformat()},
        "items": items,
    }


def availability(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    start_time: str,
    end_time: str,
    exclude_meeting_id: int | None = None,
) -> list[dict[str, Any]]:
    start_dt = parse_local_datetime(start_time, "开始时间")
    end_dt = parse_local_datetime(end_time, "结束时间")
    if end_dt <= start_dt:
        raise validation_error("结束时间必须晚于开始时间")
    start_s, end_s = to_local_str(start_dt), to_local_str(end_dt)

    excluded_room_id = None
    if exclude_meeting_id:
        excluded = conn.execute(
            "SELECT room_id FROM meetings WHERE id = ?", (exclude_meeting_id,)
        ).fetchone()
        if excluded:
            excluded_room_id = excluded["room_id"]

    rooms = conn.execute("SELECT * FROM rooms ORDER BY is_active DESC, id").fetchall()
    result: list[dict[str, Any]] = []
    for room in rooms:
        # 停用会议室不参与新的预约；仅在编辑会议时保留该会议原先占用的停用会议室选项。
        if not room["is_active"] and room["id"] != excluded_room_id:
            continue
        conflicting = conn.execute(
            """SELECT m.id, m.title, m.start_time, m.end_time, m.organizer_id,
                      EXISTS (
                          SELECT 1 FROM meeting_participants mp
                          WHERE mp.meeting_id = m.id AND mp.user_id = :actor_id
                      ) AS actor_participant
               FROM meetings m
               WHERE m.room_id = :room_id AND m.status = 'scheduled'
                 AND m.start_time < :range_end AND m.end_time > :range_start
                 AND (:exclude_id IS NULL OR m.id <> :exclude_id)
               ORDER BY m.start_time LIMIT 1""",
            {
                "actor_id": actor["id"],
                "room_id": room["id"],
                "range_end": end_s,
                "range_start": start_s,
                "exclude_id": exclude_meeting_id,
            },
        ).fetchone()
        item = serialize_room(room)
        item["available"] = conflicting is None
        if conflicting is None:
            item["conflict"] = None
        else:
            visible = (
                actor.get("role") == "admin"
                or conflicting["organizer_id"] == actor["id"]
                or bool(conflicting["actor_participant"])
            )
            if visible:
                item["conflict"] = {
                    "id": conflicting["id"],
                    "title": conflicting["title"],
                    "start_time": conflicting["start_time"],
                    "end_time": conflicting["end_time"],
                }
            else:
                item["conflict"] = {
                    "start_time": conflicting["start_time"],
                    "end_time": conflicting["end_time"],
                    "restricted": True,
                }
        result.append(item)
    return result
