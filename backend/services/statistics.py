"""仪表盘与统计查询。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from ..errors import validation_error
from ..timeutil import (
    day_after_start_str,
    day_start_str,
    now_local,
    parse_date,
    to_local_str,
)
from . import meetings as meeting_service
from . import notifications
from .common import require_admin


def _period_filters(
    date_from: str | None,
    date_to: str | None,
) -> tuple[list[str], dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {}
    from_d = parse_date(date_from, "开始日期") if date_from else None
    to_d = parse_date(date_to, "结束日期") if date_to else None
    if from_d and to_d and from_d > to_d:
        raise validation_error("开始日期不能晚于结束日期")
    if from_d:
        clauses.append("m.start_time >= :period_from")
        params["period_from"] = day_start_str(from_d)
    if to_d:
        clauses.append("m.start_time < :period_to")
        params["period_to"] = day_after_start_str(to_d)
    return clauses, params


def overview(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """管理员全局会议统计（可按会议开始日期筛选）。"""
    require_admin(actor)
    current = (now or now_local()).replace(microsecond=0)
    now_s = to_local_str(current)
    period_clauses, period_params = _period_filters(date_from, date_to)
    meeting_where = " AND ".join(["1 = 1", *period_clauses])

    summary_row = conn.execute(
        f"""SELECT
               COUNT(*) AS total_meetings,
               COALESCE(SUM(CASE WHEN m.status='scheduled' AND m.end_time <= :now_s THEN 1 ELSE 0 END), 0) AS ended_meetings,
               COALESCE(SUM(CASE WHEN m.status='scheduled' AND m.start_time <= :now_s AND m.end_time > :now_s THEN 1 ELSE 0 END), 0) AS ongoing_meetings,
               COALESCE(SUM(CASE WHEN m.status='scheduled' AND m.start_time > :now_s THEN 1 ELSE 0 END), 0) AS upcoming_meetings,
               COALESCE(SUM(CASE WHEN m.status='cancelled' THEN 1 ELSE 0 END), 0) AS cancelled_meetings
            FROM meetings m
            WHERE {meeting_where}""",
        {**period_params, "now_s": now_s},
    ).fetchone()
    total_meetings = int(summary_row["total_meetings"] or 0)

    status_breakdown = {
        "upcoming": int(summary_row["upcoming_meetings"]),
        "ongoing": int(summary_row["ongoing_meetings"]),
        "ended": int(summary_row["ended_meetings"]),
        "cancelled": int(summary_row["cancelled_meetings"]),
    }

    invitation_rows = conn.execute(
        f"""SELECT mp.invitation_status AS status, COUNT(*) AS count
            FROM meeting_participants mp
            JOIN meetings m ON m.id = mp.meeting_id
            WHERE m.status = 'scheduled' AND {meeting_where}
            GROUP BY mp.invitation_status""",
        {**period_params, "now_s": now_s},
    ).fetchall()
    invitation_map = {row["status"]: int(row["count"]) for row in invitation_rows}
    invitation = {
        "pending": invitation_map.get("pending", 0),
        "accepted": invitation_map.get("accepted", 0),
        "declined": invitation_map.get("declined", 0),
    }
    invitation["total"] = sum(invitation.values())
    invitation["response_rate"] = (
        round((invitation["accepted"] + invitation["declined"]) / invitation["total"] * 100, 1)
        if invitation["total"]
        else 0.0
    )
    invitation["acceptance_rate"] = (
        round(invitation["accepted"] / invitation["total"] * 100, 1)
        if invitation["total"]
        else 0.0
    )

    # 到会率只统计已开始（进行中或已结束）的有效会议，避免把未来会议的“已接受”计入分母
    checkin_row = conn.execute(
        f"""SELECT
               COUNT(*) AS expected,
               COALESCE(SUM(CASE WHEN a.user_id IS NOT NULL THEN 1 ELSE 0 END), 0) AS checked_in
            FROM meeting_participants mp
            JOIN meetings m ON m.id = mp.meeting_id
            LEFT JOIN attendances a
              ON a.meeting_id = mp.meeting_id AND a.user_id = mp.user_id
            WHERE m.status = 'scheduled' AND m.start_time <= :now_s
              AND mp.invitation_status = 'accepted' AND {meeting_where}""",
        {**period_params, "now_s": now_s},
    ).fetchone()
    expected = int(checkin_row["expected"] or 0)
    checked_in = int(checkin_row["checked_in"] or 0)
    checkin = {
        "expected": expected,
        "checked_in": checked_in,
        "not_checked_in": max(expected - checked_in, 0),
        "rate": round(checked_in / expected * 100, 1) if expected else 0.0,
    }

    department_rows = conn.execute(
        f"""SELECT
               d.id AS department_id,
               d.name AS department_name,
               (SELECT COUNT(*) FROM users u2
                 WHERE u2.department_id = d.id AND u2.role = 'employee' AND u2.is_active = 1) AS employee_count,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL AND m.status = 'scheduled' THEN 1 ELSE 0 END), 0) AS meeting_count,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL AND m.status = 'cancelled' THEN 1 ELSE 0 END), 0) AS cancelled_count,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL AND m.status = 'scheduled' AND m.end_time <= :now_s THEN 1 ELSE 0 END), 0) AS ended_count
            FROM departments d
            LEFT JOIN users u ON u.department_id = d.id
            LEFT JOIN meetings m ON m.organizer_id = u.id
                AND {meeting_where}
            GROUP BY d.id
            ORDER BY meeting_count DESC, d.id""",
        {**period_params, "now_s": now_s},
    ).fetchall()
    department_stats = [
        {
            "department_id": int(row["department_id"]),
            "department_name": row["department_name"],
            "employee_count": int(row["employee_count"]),
            "meeting_count": int(row["meeting_count"]),
            "cancelled_count": int(row["cancelled_count"]),
            "ended_count": int(row["ended_count"]),
        }
        for row in department_rows
    ]

    room_rows = conn.execute(
        f"""SELECT
               r.id AS room_id,
               r.name AS room_name,
               r.location AS room_location,
               r.capacity,
               COUNT(m.id) AS meeting_count,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL
                   THEN CAST(ROUND((julianday(m.end_time) - julianday(m.start_time)) * 1440) AS INTEGER)
                   ELSE 0 END), 0) AS booked_minutes,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL THEN
                   (SELECT COUNT(*) FROM attendances a WHERE a.meeting_id = m.id) ELSE 0 END), 0) AS checked_in_count,
               COALESCE(SUM(CASE WHEN m.id IS NOT NULL THEN
                   (SELECT COUNT(*) FROM meeting_participants p
                     WHERE p.meeting_id = m.id AND p.invitation_status = 'accepted') ELSE 0 END), 0) AS accepted_count
            FROM rooms r
            LEFT JOIN meetings m ON m.room_id = r.id AND m.status = 'scheduled'
                AND {meeting_where}
            GROUP BY r.id
            ORDER BY r.id""",
        {**period_params, "now_s": now_s},
    ).fetchall()
    total_booked = sum(int(row["booked_minutes"]) for row in room_rows)
    room_stats = []
    for row in room_rows:
        item = {
            "room_id": int(row["room_id"]),
            "room_name": row["room_name"],
            "room_location": row["room_location"],
            "capacity": int(row["capacity"]),
            "meeting_count": int(row["meeting_count"]),
            "booked_minutes": int(row["booked_minutes"]),
            "checked_in_count": int(row["checked_in_count"]),
            "accepted_count": int(row["accepted_count"]),
        }
        item["booking_share"] = (
            round(item["booked_minutes"] / total_booked * 100, 1) if total_booked else 0.0
        )
        room_stats.append(item)

    return {
        "scope": "global",
        "period": {"from": date_from, "to": date_to},
        "generated_at": now_s,
        "summary": {
            "total_meetings": total_meetings,
            **status_breakdown,
        },
        "status_breakdown": status_breakdown,
        "invitation": invitation,
        "checkin": checkin,
        "department_stats": department_stats,
        "room_stats": room_stats,
        "total_booked_minutes": total_booked,
    }


def dashboard(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = (now or now_local()).replace(microsecond=0)
    now_s = to_local_str(current)
    is_admin = actor.get("role") == "admin"
    today_start = day_start_str(current.date())
    tomorrow_start = day_after_start_str(current.date())

    # 通过会议列表服务复用权限范围、派生状态与“我的邀请状态”
    upcoming_page = meeting_service.list_meetings(
        conn, actor, scope="all", page=1, page_size=50, now=current
    )
    active = [
        item for item in upcoming_page["items"] if item["state"] in ("upcoming", "ongoing")
    ]
    pending_invitations = [
        item
        for item in meeting_service.list_meetings(
            conn, actor, scope="participated", page=1, page_size=100, now=current
        )["items"]
        if item["my_invitation_status"] == "pending"
        and item["status"] == "scheduled"
        and item["end_time"] > now_s
    ]
    organized_ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM meetings WHERE organizer_id = ? AND status = 'scheduled'",
            (actor["id"],),
        ).fetchall()
    ]
    pending_count = int(
        conn.execute(
            """SELECT COUNT(*) AS n
               FROM meeting_participants mp JOIN meetings m ON m.id = mp.meeting_id
               WHERE mp.user_id = ? AND mp.invitation_status = 'pending'
                 AND m.status = 'scheduled' AND m.end_time > ?""",
            (actor["id"], now_s),
        ).fetchone()["n"]
    )
    today_count = int(
        conn.execute(
            """SELECT COUNT(*) AS n FROM meetings
               WHERE status = 'scheduled' AND start_time >= ? AND start_time < ?""",
            (today_start, tomorrow_start),
        ).fetchone()["n"]
    )
    active_employee_count = int(
        conn.execute(
            "SELECT COUNT(*) AS n FROM users WHERE role = 'employee' AND is_active = 1"
        ).fetchone()["n"]
    )
    active_room_count = int(
        conn.execute("SELECT COUNT(*) AS n FROM rooms WHERE is_active = 1").fetchone()["n"]
    )
    unread = notifications.unread_count(conn, actor["id"])
    recent = notifications.list_notifications(conn, actor, limit=5)["items"]
    if is_admin:
        upcoming_count = int(
            conn.execute(
                "SELECT COUNT(*) AS n FROM meetings WHERE status = 'scheduled' AND end_time > ?",
                (now_s,),
            ).fetchone()["n"]
        )
    else:
        upcoming_count = int(
            conn.execute(
                """SELECT COUNT(*) AS n FROM meetings m
                   WHERE m.status = 'scheduled' AND m.end_time > ?
                     AND (m.organizer_id = ? OR EXISTS (
                         SELECT 1 FROM meeting_participants mp
                         WHERE mp.meeting_id = m.id AND mp.user_id = ?))""",
                (now_s, actor["id"], actor["id"]),
            ).fetchone()["n"]
        )

    return {
        "role": actor["role"],
        "server_now": now_s,
        "summary": {
            "upcoming_count": upcoming_count,
            "pending_invitation_count": pending_count,
            "organized_count": len(organized_ids),
            "unread_notifications": unread,
            "today_meeting_count": today_count,
            "active_employee_count": active_employee_count,
            "active_room_count": active_room_count,
        },
        "next_meetings": active[:5],
        "pending_invitations": pending_invitations[:5],
        "recent_notifications": recent,
    }
