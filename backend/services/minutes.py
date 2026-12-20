"""会议纪要：仅会议组织者可维护，有会议访问权限的人员可查看。"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..db import transaction
from ..errors import conflict, forbidden, not_found, validation_error
from ..timeutil import now_local, to_local_str, utc_from_local
from .common import get_int, get_text, parse_int_value, require_object
from .meetings import load_minutes


def _meeting_row(conn: sqlite3.Connection, meeting_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if row is None:
        raise not_found("会议不存在")
    return row


def _ensure_can_view(conn: sqlite3.Connection, actor: dict[str, Any], meeting: sqlite3.Row) -> None:
    if actor.get("role") == "admin" or meeting["organizer_id"] == actor["id"]:
        return
    participates = conn.execute(
        "SELECT 1 FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
        (meeting["id"], actor["id"]),
    ).fetchone()
    if participates is None:
        raise forbidden("您没有权限查看该会议的会议纪要")


def get_minutes(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
) -> dict[str, Any]:
    meeting = _meeting_row(conn, meeting_id)
    _ensure_can_view(conn, actor, meeting)
    data = load_minutes(conn, meeting_id)
    if data is None:
        raise not_found("该会议尚未创建会议纪要")
    return data


def save_minutes(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    data: Any,
    *,
    now: Any = None,
) -> dict[str, Any]:
    payload = require_object(data)
    meeting = _meeting_row(conn, meeting_id)
    if meeting["organizer_id"] != actor["id"]:
        raise forbidden("会议纪要由会议组织者负责维护，您只能查看")
    if meeting["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "已取消的会议不能创建或修改会议纪要")
    current = now or now_local()
    now_s = to_local_str(current.replace(microsecond=0))
    if now_s < meeting["end_time"]:
        raise conflict("MEETING_NOT_ENDED", "会议结束后方可创建或修改会议纪要")

    content = get_text(payload, "content", "会议内容", required=True, max_len=20000)
    discussion = get_text(payload, "discussion", "讨论事项", max_len=20000)
    conclusions = get_text(payload, "conclusions", "会议结论", max_len=20000)

    raw_items = payload.get("action_items", [])
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        raise validation_error("待办事项必须为数组")
    if len(raw_items) > 50:
        raise validation_error("待办事项最多 50 条")
    action_items: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_items, start=1):
        if not isinstance(raw, dict):
            raise validation_error(f"第 {index} 条待办事项格式不正确")
        item_content = get_text(
            raw, "content", f"第 {index} 条待办事项内容", required=True, max_len=500
        )
        owner_id = get_int(
            raw, "owner_id", f"第 {index} 条待办事项责任人", required=True, min_value=1
        )
        action_items.append({"content": item_content, "owner_id": owner_id})

    owner_ids = sorted({item["owner_id"] for item in action_items})
    for owner_id in owner_ids:
        if conn.execute("SELECT 1 FROM users WHERE id = ?", (owner_id,)).fetchone() is None:
            raise validation_error("待办事项责任人不存在", details={"owner_id": owner_id})

    occurred = utc_from_local(current.replace(microsecond=0))
    with transaction(conn, immediate=True):
        fresh = _meeting_row(conn, meeting_id)
        if fresh["status"] == "cancelled":
            raise conflict("MEETING_CANCELLED", "已取消的会议不能创建或修改会议纪要")
        conn.execute(
            """INSERT INTO meeting_minutes
               (meeting_id, content, discussion, conclusions, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(meeting_id) DO UPDATE SET
                   content = excluded.content,
                   discussion = excluded.discussion,
                   conclusions = excluded.conclusions,
                   updated_at = excluded.updated_at""",
            (meeting_id, content, discussion, conclusions, actor["id"], occurred, occurred),
        )
        conn.execute("DELETE FROM action_items WHERE meeting_id = ?", (meeting_id,))
        for position, item in enumerate(action_items):
            conn.execute(
                """INSERT INTO action_items(meeting_id, content, owner_id, position, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (meeting_id, item["content"], item["owner_id"], position, occurred),
            )
    return load_minutes(conn, meeting_id)
