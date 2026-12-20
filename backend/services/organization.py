"""部门管理。"""

from __future__ import annotations

import sqlite3
from typing import Any

from ..db import transaction
from ..errors import conflict, not_found, validation_error
from ..timeutil import utc_now_iso
from .common import get_text, require_admin, require_object


def serialize_department(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return dict(row)


def _fetch_department(conn: sqlite3.Connection, department_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT d.id, d.name, d.description, d.created_at, d.updated_at,
                  (SELECT COUNT(*) FROM users u
                    WHERE u.department_id = d.id AND u.is_active = 1) AS employee_count
           FROM departments d WHERE d.id = ?""",
        (department_id,),
    ).fetchone()


def list_departments(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT d.id, d.name, d.description, d.created_at, d.updated_at,
                  (SELECT COUNT(*) FROM users u
                    WHERE u.department_id = d.id AND u.is_active = 1) AS employee_count
           FROM departments d ORDER BY d.id"""
    ).fetchall()
    return [dict(row) for row in rows]


def get_department(conn: sqlite3.Connection, department_id: int) -> dict[str, Any]:
    row = _fetch_department(conn, department_id)
    if row is None:
        raise not_found("部门不存在")
    return dict(row)


def create_department(conn: sqlite3.Connection, actor: dict[str, Any], data: Any) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    name = get_text(payload, "name", "部门名称", required=True, max_len=50)
    description = get_text(payload, "description", "部门描述", max_len=500)
    now = utc_now_iso()
    try:
        with transaction(conn, immediate=True):
            cur = conn.execute(
                "INSERT INTO departments(name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, description, now, now),
            )
            new_id = int(cur.lastrowid)
    except sqlite3.IntegrityError as exc:
        raise conflict("DUPLICATE_DEPARTMENT", "部门名称已存在") from exc
    return get_department(conn, new_id)


def update_department(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    department_id: int,
    data: Any,
) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    current = conn.execute("SELECT * FROM departments WHERE id = ?", (department_id,)).fetchone()
    if current is None:
        raise not_found("部门不存在")
    name = payload.get("name", current["name"])
    description = payload.get("description", current["description"])
    if not isinstance(name, str) or not name.strip():
        raise validation_error("部门名称不能为空")
    name = name.strip()
    if len(name) > 50:
        raise validation_error("部门名称不能超过 50 个字符")
    if not isinstance(description, str) or len(description.strip()) > 500:
        raise validation_error("部门描述格式不正确或超过 500 个字符")
    description = description.strip()
    try:
        with transaction(conn, immediate=True):
            conn.execute(
                "UPDATE departments SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                (name, description, utc_now_iso(), department_id),
            )
    except sqlite3.IntegrityError as exc:
        raise conflict("DUPLICATE_DEPARTMENT", "部门名称已存在") from exc
    return get_department(conn, department_id)
