"""站内通知。"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..db import transaction
from ..errors import not_found
from ..timeutil import utc_now_iso


def create_notification(
    conn: sqlite3.Connection,
    *,
    user_id: int,
    type: str,
    title: str,
    body: str,
    meeting_id: int | None,
    created_at: str | None = None,
    read_at: str | None = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO notifications(user_id, type, title, body, meeting_id, created_at, read_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user_id, type, title, body, meeting_id, created_at or utc_now_iso(), read_at),
    )
    return int(cur.lastrowid)


def unread_count(conn: sqlite3.Connection, user_id: int) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) AS n FROM notifications WHERE user_id = ? AND read_at IS NULL",
            (user_id,),
        ).fetchone()["n"]
    )


def list_notifications(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    unread_only: bool = False,
    limit: int = 100,
) -> dict[str, Any]:
    where = "user_id = ?"
    params: list[Any] = [actor["id"]]
    if unread_only:
        where += " AND read_at IS NULL"
    rows = conn.execute(
        f"""SELECT n.id, n.type, n.title, n.body, n.meeting_id, n.created_at, n.read_at,
                   m.title AS meeting_title, m.status AS meeting_status
            FROM notifications n
            LEFT JOIN meetings m ON m.id = n.meeting_id
            WHERE n.{where}
            ORDER BY n.created_at DESC, n.id DESC LIMIT ?""",
        (*params, max(1, min(limit, 200))),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["is_read"] = item["read_at"] is not None
        items.append(item)
    return {"items": items, "unread_count": unread_count(conn, actor["id"])}


def mark_read(conn: sqlite3.Connection, actor: dict[str, Any], notification_id: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT id, read_at FROM notifications WHERE id = ? AND user_id = ?",
        (notification_id, actor["id"]),
    ).fetchone()
    if row is None:
        raise not_found("通知不存在")
    if row["read_at"] is None:
        with transaction(conn, immediate=True):
            conn.execute(
                "UPDATE notifications SET read_at = ? WHERE id = ? AND user_id = ?",
                (utc_now_iso(), notification_id, actor["id"]),
            )
    return {"ok": True, "unread_count": unread_count(conn, actor["id"])}


def mark_all_read(conn: sqlite3.Connection, actor: dict[str, Any]) -> dict[str, Any]:
    with transaction(conn, immediate=True):
        conn.execute(
            "UPDATE notifications SET read_at = ? WHERE user_id = ? AND read_at IS NULL",
            (utc_now_iso(), actor["id"]),
        )
    return {"ok": True, "unread_count": 0}
