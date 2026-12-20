"""会议、参会人员、邀请确认与签到业务。

所有会改变多张表数据的操作均在单个 SQLite 事务中完成。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any

from .. import security
from ..db import transaction
from ..errors import ApiError, conflict, forbidden, not_found, validation_error
from ..timeutil import (
    day_after_start_str,
    day_start_str,
    now_local,
    parse_date,
    parse_local_datetime,
    state_for,
    to_local_str,
    utc_from_local,
)
from . import notifications
from .common import (
    get_id_list,
    get_int,
    get_text,
    like_pattern,
    parse_int_value,
    placeholders,
    require_object,
    unique_in_order,
)

CHECK_IN_OPEN_MINUTES = 30


def _as_now(now: datetime | None) -> datetime:
    current = now or now_local()
    return current.replace(microsecond=0)


def _human_time(local_iso: str) -> str:
    dt = datetime.strptime(local_iso, "%Y-%m-%dT%H:%M:%S")
    return f"{dt.month}月{dt.day}日 {dt:%H:%M}"


def _room_or_error(conn: sqlite3.Connection, room_id: int) -> sqlite3.Row:
    room = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if room is None:
        raise validation_error("所选会议室不存在")
    return room


def _find_conflict(
    conn: sqlite3.Connection,
    room_id: int,
    start_time: str,
    end_time: str,
    exclude_meeting_id: int | None = None,
) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT id, title, start_time, end_time
           FROM meetings
           WHERE room_id = ? AND status = 'scheduled'
             AND start_time < ? AND end_time > ?
             AND (? IS NULL OR id <> ?)
           ORDER BY start_time LIMIT 1""",
        (room_id, end_time, start_time, exclude_meeting_id, exclude_meeting_id),
    ).fetchone()


def _conflict_error(conflict_row: sqlite3.Row) -> ApiError:
    info = dict(conflict_row)
    return conflict(
        "ROOM_CONFLICT",
        f"该时间段与会议“{info['title']}”的会议室预约冲突，请调整时间或更换会议室",
        info,
    )


def _generate_unique_check_in_code(conn: sqlite3.Connection) -> str:
    for _ in range(20):
        code = security.generate_check_in_code()
        exists = conn.execute(
            "SELECT 1 FROM meetings WHERE check_in_code = ?", (code,)
        ).fetchone()
        if exists is None:
            return code
    raise RuntimeError("无法生成唯一签到码")


def _department_member_ids(conn: sqlite3.Connection, department_ids: list[int]) -> list[int]:
    if not department_ids:
        return []
    marks = placeholders(len(department_ids))
    found = {
        row["id"]
        for row in conn.execute(
            f"SELECT id FROM departments WHERE id IN ({marks})", department_ids
        ).fetchall()
    }
    missing = [d for d in department_ids if d not in found]
    if missing:
        raise validation_error("所选部门不存在", details={"department_ids": missing})
    rows = conn.execute(
        f"""SELECT id FROM users
            WHERE department_id IN ({marks}) AND is_active = 1
            ORDER BY id""",
        department_ids,
    ).fetchall()
    return [int(row["id"]) for row in rows]


def _validate_invitee_ids(
    conn: sqlite3.Connection,
    requested_ids: list[int],
    *,
    allowed_inactive_ids: set[int] | None = None,
) -> list[int]:
    """校验被邀请账号存在且启用；原有停用参会人可在编辑时保留。"""
    if not requested_ids:
        return []
    allowed_inactive = allowed_inactive_ids or set()
    marks = placeholders(len(requested_ids))
    rows = conn.execute(
        f"SELECT id, is_active FROM users WHERE id IN ({marks})", requested_ids
    ).fetchall()
    by_id = {int(row["id"]): int(row["is_active"]) for row in rows}
    missing = [uid for uid in requested_ids if uid not in by_id]
    if missing:
        raise validation_error("参会人员中包含不存在的账号", details={"user_ids": missing})
    inactive_new = [
        uid for uid in requested_ids if uid not in allowed_inactive and not by_id[uid]
    ]
    if inactive_new:
        raise validation_error(
            "不能邀请已停用的账号", details={"user_ids": inactive_new}
        )
    return requested_ids


def _notify_invitation(
    conn: sqlite3.Connection,
    *,
    user_ids: list[int],
    meeting_id: int,
    title: str,
    start_time: str,
    organizer_name: str,
    occurred_at: str,
) -> None:
    body = (
        f"{organizer_name} 邀请您参加《{title}》，会议时间：{_human_time(start_time)}，"
        "请及时确认是否参会。"
    )
    for user_id in user_ids:
        notifications.create_notification(
            conn,
            user_id=user_id,
            type="invitation",
            title=f"会议邀请：{title}",
            body=body,
            meeting_id=meeting_id,
            created_at=occurred_at,
        )


def _notify_schedule_change(
    conn: sqlite3.Connection,
    *,
    user_ids: list[int],
    meeting_id: int,
    title: str,
    start_time: str,
    occurred_at: str,
) -> None:
    body = (
        f"《{title}》的会议时间或会议室已调整，新的会议时间为 {_human_time(start_time)}。"
        "您的参会确认已重置为待确认，请重新确认是否参加。"
    )
    for user_id in user_ids:
        notifications.create_notification(
            conn,
            user_id=user_id,
            type="meeting_updated",
            title=f"会议安排变更：{title}",
            body=body,
            meeting_id=meeting_id,
            created_at=occurred_at,
        )


def _notify_cancelled(
    conn: sqlite3.Connection,
    *,
    user_ids: list[int],
    meeting_id: int,
    title: str,
    start_time: str,
    occurred_at: str,
) -> None:
    body = (
        f"原定于 {_human_time(start_time)} 举行的《{title}》已取消，"
        "会议室预约已释放，感谢您的关注。"
    )
    for user_id in user_ids:
        notifications.create_notification(
            conn,
            user_id=user_id,
            type="meeting_cancelled",
            title=f"会议已取消：{title}",
            body=body,
            meeting_id=meeting_id,
            created_at=occurred_at,
        )


def _summary_params(actor: dict[str, Any]) -> dict[str, Any]:
    return {"actor_id": actor["id"]}


def _serialize_summary(
    row: sqlite3.Row | dict[str, Any],
    actor: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    item = dict(row)
    item["has_minutes"] = bool(item.get("has_minutes"))
    item["state"] = state_for(item["start_time"], item["end_time"], item["status"], now)
    item["my_checked_in_at"] = item.get("my_checked_in_at")
    start_dt = datetime.strptime(item["start_time"], "%Y-%m-%dT%H:%M:%S")
    open_at = to_local_str(start_dt - timedelta(minutes=CHECK_IN_OPEN_MINUTES))
    item["check_in_open_at"] = open_at
    now_s = to_local_str(now)
    item["check_in_window_open"] = (
        item["status"] == "scheduled" and open_at <= now_s < item["end_time"]
    )
    item["can_check_in"] = bool(
        item.get("my_invitation_status") == "accepted"
        and item["status"] == "scheduled"
        and item["my_checked_in_at"] is None
        and open_at <= now_s < item["end_time"]
    )
    if item["organizer_id"] == actor["id"]:
        item["my_relation"] = "organizer"
    elif item.get("my_invitation_status") is not None:
        item["my_relation"] = "participant"
    else:
        item["my_relation"] = "admin"
    return item


def list_meetings(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    scope: str = "all",
    state: str | None = None,
    keyword: str | None = None,
    room_id: int | None = None,
    department_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    page: int = 1,
    page_size: int = 8,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = _as_now(now)
    now_s = to_local_str(current)
    if scope not in ("all", "organized", "participated", "history"):
        raise validation_error("会议查询范围不正确")
    if state in ("", "all"):
        state = None
    if state is not None and state not in ("upcoming", "ongoing", "ended", "cancelled"):
        raise validation_error("会议状态筛选条件不正确")
    page = max(1, int(page))
    page_size = max(1, min(int(page_size), 50))

    where: list[str] = []
    params: dict[str, Any] = {"now_s": now_s}

    if actor.get("role") != "admin":
        where.append(
            "(v.organizer_id = :actor_id OR EXISTS ("
            "SELECT 1 FROM meeting_participants mp "
            "WHERE mp.meeting_id = v.id AND mp.user_id = :actor_id))"
        )
        params["actor_id"] = actor["id"]
    if scope == "organized":
        where.append("v.organizer_id = :actor_id")
        params["actor_id"] = actor["id"]
    elif scope == "participated":
        where.append(
            "EXISTS (SELECT 1 FROM meeting_participants mp "
            "WHERE mp.meeting_id = v.id AND mp.user_id = :actor_id)"
        )
        params["actor_id"] = actor["id"]
    elif scope == "history":
        where.append("(v.status = 'cancelled' OR v.end_time <= :now_s)")

    if state == "upcoming":
        where.append("v.status = 'scheduled' AND v.start_time > :now_s")
    elif state == "ongoing":
        where.append(
            "v.status = 'scheduled' AND v.start_time <= :now_s AND v.end_time > :now_s"
        )
    elif state == "ended":
        where.append("v.status = 'scheduled' AND v.end_time <= :now_s")
    elif state == "cancelled":
        where.append("v.status = 'cancelled'")

    if keyword and keyword.strip():
        pattern = like_pattern(keyword.strip())
        params["kw"] = pattern
        where.append(
            "(v.title LIKE :kw ESCAPE '\\' OR mx.content LIKE :kw ESCAPE '\\' "
            "OR mx.agenda LIKE :kw ESCAPE '\\' OR v.room_name LIKE :kw ESCAPE '\\' "
            "OR v.organizer_name LIKE :kw ESCAPE '\\')"
        )
    if room_id is not None:
        where.append("v.room_id = :room_id")
        params["room_id"] = room_id
    if department_id is not None:
        where.append("v.organizer_department_id = :department_id")
        params["department_id"] = department_id
    if date_from:
        where.append("v.start_time >= :date_from")
        params["date_from"] = day_start_str(parse_date(date_from, "开始日期"))
    if date_to:
        where.append("v.start_time < :date_to")
        params["date_to"] = day_after_start_str(parse_date(date_to, "结束日期"))
    if date_from and date_to:
        if parse_date(date_from) > parse_date(date_to):
            raise validation_error("开始日期不能晚于结束日期")

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    from_sql = "FROM v_meeting_summary v JOIN meetings mx ON mx.id = v.id"
    total = int(
        conn.execute(f"SELECT COUNT(*) AS n {from_sql}{where_sql}", params).fetchone()["n"]
    )
    query_params = dict(params)
    query_params["actor_id"] = actor["id"]
    query_params["limit"] = page_size
    query_params["offset"] = (page - 1) * page_size
    rows = conn.execute(
        f"""SELECT v.*,
                   (SELECT mp.invitation_status FROM meeting_participants mp
                     WHERE mp.meeting_id = v.id AND mp.user_id = :actor_id) AS my_invitation_status,
                   (SELECT a.check_in_at FROM attendances a
                     WHERE a.meeting_id = v.id AND a.user_id = :actor_id) AS my_checked_in_at
            {from_sql}{where_sql}
            ORDER BY
                CASE WHEN v.status = 'scheduled' AND v.end_time > :now_s THEN 0 ELSE 1 END,
                CASE WHEN v.status = 'scheduled' AND v.end_time > :now_s THEN v.start_time END ASC,
                v.start_time DESC, v.id DESC
            LIMIT :limit OFFSET :offset""",
        query_params,
    ).fetchall()
    items = [_serialize_summary(row, actor, current) for row in rows]
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
        "server_now": now_s,
    }


def _get_raw_meeting(conn: sqlite3.Connection, meeting_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if row is None:
        raise not_found("会议不存在")
    return row


def _participant_row(
    conn: sqlite3.Connection, meeting_id: int, user_id: int
) -> sqlite3.Row | None:
    return conn.execute(
        """SELECT mp.*, a.check_in_at
           FROM meeting_participants mp
           LEFT JOIN attendances a
             ON a.meeting_id = mp.meeting_id AND a.user_id = mp.user_id
           WHERE mp.meeting_id = ? AND mp.user_id = ?""",
        (meeting_id, user_id),
    ).fetchone()


def _ensure_can_manage(conn: sqlite3.Connection, actor: dict[str, Any], meeting: sqlite3.Row) -> None:
    if actor.get("role") != "admin" and meeting["organizer_id"] != actor["id"]:
        raise forbidden("只有会议组织者或系统管理员可以管理该会议")


def load_minutes(conn: sqlite3.Connection, meeting_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """SELECT mm.meeting_id, mm.content, mm.discussion, mm.conclusions,
                  mm.created_by, mm.created_at, mm.updated_at,
                  u.name AS created_by_name
           FROM meeting_minutes mm JOIN users u ON u.id = mm.created_by
           WHERE mm.meeting_id = ?""",
        (meeting_id,),
    ).fetchone()
    if row is None:
        return None
    data = dict(row)
    items = conn.execute(
        """SELECT ai.id, ai.content, ai.owner_id, ai.position, ai.created_at,
                  u.name AS owner_name, u.title AS owner_title,
                  d.name AS owner_department, u.is_active AS owner_is_active
           FROM action_items ai
           JOIN users u ON u.id = ai.owner_id
           LEFT JOIN departments d ON d.id = u.department_id
           WHERE ai.meeting_id = ?
           ORDER BY ai.position, ai.id""",
        (meeting_id,),
    ).fetchall()
    data["action_items"] = [
        {**dict(item), "owner_is_active": bool(item["owner_is_active"])} for item in items
    ]
    return data


def _build_detail(
    conn: sqlite3.Connection,
    meeting_id: int,
    actor: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    row = conn.execute(
        """SELECT v.*, m.content, m.agenda, m.check_in_code, m.cancelled_by,
                  cb.name AS cancelled_by_name,
                  u.title AS organizer_title, u.email AS organizer_email,
                  u.employee_no AS organizer_employee_no, u.is_active AS organizer_is_active,
                  r.description AS room_description, r.is_active AS room_is_active
           FROM v_meeting_summary v
           JOIN meetings m ON m.id = v.id
           JOIN rooms r ON r.id = m.room_id
           JOIN users u ON u.id = m.organizer_id
           LEFT JOIN users cb ON cb.id = m.cancelled_by
           WHERE v.id = ?""",
        (meeting_id,),
    ).fetchone()
    if row is None:
        raise not_found("会议不存在")
    is_admin = actor.get("role") == "admin"
    is_organizer = row["organizer_id"] == actor["id"]
    my_participation = _participant_row(conn, meeting_id, actor["id"])
    if not (is_admin or is_organizer or my_participation is not None):
        raise forbidden("您没有权限访问该会议")

    can_manage = is_admin or is_organizer
    participant_rows = conn.execute(
        """SELECT mp.user_id, mp.invitation_status, mp.invited_at, mp.responded_at,
                  u.name, u.username, u.employee_no, u.role, u.title, u.email, u.phone,
                  u.is_active, u.department_id, d.name AS department_name,
                  a.check_in_at
           FROM meeting_participants mp
           JOIN users u ON u.id = mp.user_id
           LEFT JOIN departments d ON d.id = u.department_id
           LEFT JOIN attendances a
             ON a.meeting_id = mp.meeting_id AND a.user_id = mp.user_id
           WHERE mp.meeting_id = ?
           ORDER BY mp.invited_at, mp.user_id""",
        (meeting_id,),
    ).fetchall()
    participants: list[dict[str, Any]] = []
    for participant in participant_rows:
        p = dict(participant)
        p["is_active"] = bool(p["is_active"])
        p["checked_in"] = p["check_in_at"] is not None
        if not can_manage:
            p.pop("check_in_at", None)
        p["responded_at"] = p["responded_at"]
        participants.append(p)

    now_s = to_local_str(now)
    start_dt = datetime.strptime(row["start_time"], "%Y-%m-%dT%H:%M:%S")
    end_dt = datetime.strptime(row["end_time"], "%Y-%m-%dT%H:%M:%S")
    open_s = to_local_str(start_dt - timedelta(minutes=CHECK_IN_OPEN_MINUTES))
    state = state_for(row["start_time"], row["end_time"], row["status"], now)
    scheduled = row["status"] == "scheduled"
    my_status = my_participation["invitation_status"] if my_participation else None
    my_checked = my_participation["check_in_at"] if my_participation else None
    my_checked_in = my_checked is not None
    window_state = "closed"
    if scheduled:
        if now_s < open_s:
            window_state = "not_open"
        elif now_s < row["end_time"]:
            window_state = "open"
        else:
            window_state = "closed"
    permissions = {
        "can_edit": can_manage and scheduled,
        "can_cancel": can_manage and scheduled,
        "can_manage_participants": can_manage and scheduled,
        "can_edit_minutes": is_organizer and scheduled and state == "ended",
        "can_respond": bool(
            my_participation is not None
            and scheduled
            and now_s < row["end_time"]
            and not my_checked_in
        ),
        "can_check_in": bool(
            my_status == "accepted"
            and scheduled
            and not my_checked_in
            and window_state == "open"
        ),
    }
    data = dict(row)
    data["has_minutes"] = bool(data["has_minutes"])
    data["state"] = state
    data["room_is_active"] = bool(data["room_is_active"])
    data["organizer_is_active"] = bool(data["organizer_is_active"])
    data["participants"] = participants
    data["my_invitation_status"] = my_status
    data["my_checked_in_at"] = my_checked
    data["my_relation"] = (
        "organizer" if is_organizer else ("participant" if my_participation else "admin")
    )
    data["permissions"] = permissions
    data["check_in_window"] = {
        "opens_at": open_s,
        "closes_at": row["end_time"],
        "state": window_state,
        "is_open": window_state == "open",
    }
    data["minutes"] = load_minutes(conn, meeting_id) if data["has_minutes"] else None
    data["server_now"] = now_s
    if can_manage and scheduled:
        data["check_in_code"] = row["check_in_code"]
    else:
        data["check_in_code"] = None
    # 不向客户端返回内部签到码列（无权限时直接剔除）
    data.pop("cancelled_by", None)
    return data


def get_meeting_detail(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    return _build_detail(conn, meeting_id, actor, _as_now(now))


def create_meeting(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    data: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = require_object(data)
    current = _as_now(now)
    occurred = utc_from_local(current)
    title = get_text(payload, "title", "会议主题", required=True, max_len=120)
    content = get_text(payload, "content", "会议内容", max_len=10000)
    agenda = get_text(payload, "agenda", "会议议程", max_len=10000)
    start_dt = parse_local_datetime(payload.get("start_time"), "开始时间")
    end_dt = parse_local_datetime(payload.get("end_time"), "结束时间")
    if end_dt <= start_dt:
        raise validation_error("结束时间必须晚于开始时间")
    start_s, end_s = to_local_str(start_dt), to_local_str(end_dt)
    room_id = get_int(payload, "room_id", "会议室", required=True, min_value=1)
    explicit_ids = get_id_list(payload, "invitee_ids", "参会人员")
    department_ids = get_id_list(payload, "department_ids", "邀请部门")

    try:
        with transaction(conn, immediate=True):
            room = _room_or_error(conn, room_id)
            if not room["is_active"]:
                raise validation_error("所选会议室已停用，请选择其他会议室")
            clash = _find_conflict(conn, room_id, start_s, end_s)
            if clash is not None:
                raise _conflict_error(clash)
            dept_members = _department_member_ids(conn, department_ids)
            invitee_ids = unique_in_order([*explicit_ids, *dept_members])
            invitee_ids = _validate_invitee_ids(conn, invitee_ids)
            code = _generate_unique_check_in_code(conn)
            cur = conn.execute(
                """INSERT INTO meetings
                   (title, content, start_time, end_time, room_id, organizer_id, agenda,
                    status, check_in_code, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', ?, ?, ?)""",
                (title, content, start_s, end_s, room_id, actor["id"], agenda, code, occurred, occurred),
            )
            meeting_id = int(cur.lastrowid)
            for user_id in invitee_ids:
                conn.execute(
                    """INSERT INTO meeting_participants
                       (meeting_id, user_id, invitation_status, invited_at, responded_at)
                       VALUES (?, ?, 'pending', ?, NULL)""",
                    (meeting_id, user_id, occurred),
                )
            _notify_invitation(
                conn,
                user_ids=invitee_ids,
                meeting_id=meeting_id,
                title=title,
                start_time=start_s,
                organizer_name=actor["name"],
                occurred_at=occurred,
            )
    except sqlite3.IntegrityError as exc:
        if "ROOM_CONFLICT" in str(exc):
            raise conflict("ROOM_CONFLICT", "该会议室在所选时间段已被占用，请调整时间或更换会议室") from exc
        raise
    return _build_detail(conn, meeting_id, actor, current)


def update_meeting(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    data: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = require_object(data)
    current = _as_now(now)
    occurred = utc_from_local(current)
    existing = _get_raw_meeting(conn, meeting_id)
    _ensure_can_manage(conn, actor, existing)
    if existing["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "已取消的会议不能修改")

    title = get_text(payload, "title", "会议主题", required=True, default=existing["title"], max_len=120)
    content = get_text(payload, "content", "会议内容", default=existing["content"], max_len=10000)
    agenda = get_text(payload, "agenda", "会议议程", default=existing["agenda"], max_len=10000)
    start_dt = parse_local_datetime(payload.get("start_time", existing["start_time"]), "开始时间")
    end_dt = parse_local_datetime(payload.get("end_time", existing["end_time"]), "结束时间")
    if end_dt <= start_dt:
        raise validation_error("结束时间必须晚于开始时间")
    start_s, end_s = to_local_str(start_dt), to_local_str(end_dt)
    room_id = (
        get_int(payload, "room_id", "会议室", required=True, min_value=1)
        if "room_id" in payload
        else int(existing["room_id"])
    )
    has_invitee_field = "invitee_ids" in payload
    has_department_field = "department_ids" in payload
    explicit_ids = get_id_list(payload, "invitee_ids", "参会人员") if has_invitee_field else []
    department_ids = get_id_list(payload, "department_ids", "邀请部门") if has_department_field else []

    try:
        with transaction(conn, immediate=True):
            fresh = _get_raw_meeting(conn, meeting_id)
            if fresh["status"] == "cancelled":
                raise conflict("MEETING_CANCELLED", "已取消的会议不能修改")
            room = _room_or_error(conn, room_id)
            if room_id != fresh["room_id"] and not room["is_active"]:
                raise validation_error("所选会议室已停用，请选择其他会议室")
            clash = _find_conflict(conn, room_id, start_s, end_s, exclude_meeting_id=meeting_id)
            if clash is not None:
                raise _conflict_error(clash)

            old_participants = conn.execute(
                "SELECT user_id, invitation_status FROM meeting_participants WHERE meeting_id = ? ORDER BY user_id",
                (meeting_id,),
            ).fetchall()
            existing_ids = [int(p["user_id"]) for p in old_participants]
            existing_set = set(existing_ids)

            if has_invitee_field or has_department_field:
                desired = list(explicit_ids) if has_invitee_field else list(existing_ids)
                desired.extend(_department_member_ids(conn, department_ids))
                desired = unique_in_order(desired)
                _validate_invitee_ids(conn, desired, allowed_inactive_ids=existing_set)
                desired_set = set(desired)
                additions = [uid for uid in desired if uid not in existing_set]
                removed = [uid for uid in existing_ids if uid not in desired_set]
            else:
                desired = existing_ids
                desired_set = existing_set
                additions = []
                removed = []

            schedule_changed = (
                start_s != fresh["start_time"]
                or end_s != fresh["end_time"]
                or int(room_id) != int(fresh["room_id"])
            )
            conn.execute(
                """UPDATE meetings
                   SET title = ?, content = ?, start_time = ?, end_time = ?, room_id = ?,
                       agenda = ?, updated_at = ?
                   WHERE id = ?""",
                (title, content, start_s, end_s, room_id, agenda, occurred, meeting_id),
            )

            for user_id in removed:
                conn.execute(
                    "DELETE FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
                    (meeting_id, user_id),
                )
            for user_id in additions:
                conn.execute(
                    """INSERT INTO meeting_participants
                       (meeting_id, user_id, invitation_status, invited_at, responded_at)
                       VALUES (?, ?, 'pending', ?, NULL)""",
                    (meeting_id, user_id, occurred),
                )

            retained_existing = [uid for uid in existing_ids if uid not in set(removed)]
            if additions:
                _notify_invitation(
                    conn,
                    user_ids=additions,
                    meeting_id=meeting_id,
                    title=title,
                    start_time=start_s,
                    organizer_name=actor["name"],
                    occurred_at=occurred,
                )
            if schedule_changed:
                # 时间或会议室变化：所有受邀人重新确认，旧签到记录失效
                conn.execute(
                    "DELETE FROM attendances WHERE meeting_id = ?", (meeting_id,)
                )
                conn.execute(
                    """UPDATE meeting_participants
                       SET invitation_status = 'pending', responded_at = NULL
                       WHERE meeting_id = ?""",
                    (meeting_id,),
                )
                _notify_schedule_change(
                    conn,
                    user_ids=retained_existing,
                    meeting_id=meeting_id,
                    title=title,
                    start_time=start_s,
                    occurred_at=occurred,
                )
    except sqlite3.IntegrityError as exc:
        if "ROOM_CONFLICT" in str(exc):
            raise conflict("ROOM_CONFLICT", "该会议室在所选时间段已被占用，请调整时间或更换会议室") from exc
        raise
    return _build_detail(conn, meeting_id, actor, current)


def cancel_meeting(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = _as_now(now)
    occurred = utc_from_local(current)
    existing = _get_raw_meeting(conn, meeting_id)
    _ensure_can_manage(conn, actor, existing)
    if existing["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "该会议已经取消，无需重复操作")
    with transaction(conn, immediate=True):
        conn.execute(
            """UPDATE meetings
               SET status = 'cancelled', cancelled_at = ?, cancelled_by = ?, updated_at = ?
               WHERE id = ?""",
            (occurred, actor["id"], occurred, meeting_id),
        )
        invitee_ids = [
            int(row["user_id"])
            for row in conn.execute(
                "SELECT user_id FROM meeting_participants WHERE meeting_id = ? ORDER BY user_id",
                (meeting_id,),
            ).fetchall()
        ]
        _notify_cancelled(
            conn,
            user_ids=invitee_ids,
            meeting_id=meeting_id,
            title=existing["title"],
            start_time=existing["start_time"],
            occurred_at=occurred,
        )
    return _build_detail(conn, meeting_id, actor, current)


def respond_invitation(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    data: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = require_object(data)
    answer = get_text(payload, "status", "回复状态", required=True, max_len=20)
    if answer not in ("accepted", "declined"):
        raise validation_error("回复状态只能为已接受或已拒绝")
    current = _as_now(now)
    now_s = to_local_str(current)
    occurred = utc_from_local(current)
    meeting = _get_raw_meeting(conn, meeting_id)
    participation = conn.execute(
        "SELECT * FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
        (meeting_id, actor["id"]),
    ).fetchone()
    if participation is None:
        raise forbidden("您不是该会议的受邀参会人员")
    if meeting["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "该会议已取消，无法回复邀请")
    if now_s >= meeting["end_time"]:
        raise conflict("MEETING_ENDED", "会议已结束，无法修改参会回复")
    attendance = conn.execute(
        "SELECT check_in_at FROM attendances WHERE meeting_id = ? AND user_id = ?",
        (meeting_id, actor["id"]),
    ).fetchone()
    if attendance is not None:
        raise conflict("ALREADY_CHECKED_IN", "您已完成签到，不能修改参会回复")
    if participation["invitation_status"] != answer:
        with transaction(conn, immediate=True):
            conn.execute(
                """UPDATE meeting_participants
                   SET invitation_status = ?, responded_at = ?
                   WHERE meeting_id = ? AND user_id = ?""",
                (answer, occurred, meeting_id, actor["id"]),
            )
    return _build_detail(conn, meeting_id, actor, current)


def add_participants(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    data: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = require_object(data)
    current = _as_now(now)
    occurred = utc_from_local(current)
    explicit_ids = get_id_list(payload, "user_ids", "参会人员")
    department_ids = get_id_list(payload, "department_ids", "邀请部门")
    if not explicit_ids and not department_ids:
        raise validation_error("请至少选择一名参会人员或一个部门")
    meeting = _get_raw_meeting(conn, meeting_id)
    _ensure_can_manage(conn, actor, meeting)
    if meeting["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "已取消的会议不能调整参会人员")
    with transaction(conn, immediate=True):
        fresh = _get_raw_meeting(conn, meeting_id)
        if fresh["status"] == "cancelled":
            raise conflict("MEETING_CANCELLED", "已取消的会议不能调整参会人员")
        candidates = unique_in_order([*explicit_ids, *_department_member_ids(conn, department_ids)])
        _validate_invitee_ids(conn, candidates)
        existing_ids = {
            int(row["user_id"])
            for row in conn.execute(
                "SELECT user_id FROM meeting_participants WHERE meeting_id = ?", (meeting_id,)
            ).fetchall()
        }
        additions = [uid for uid in candidates if uid not in existing_ids]
        for user_id in additions:
            conn.execute(
                """INSERT INTO meeting_participants
                   (meeting_id, user_id, invitation_status, invited_at, responded_at)
                   VALUES (?, ?, 'pending', ?, NULL)""",
                (meeting_id, user_id, occurred),
            )
        if additions:
            conn.execute(
                "UPDATE meetings SET updated_at = ? WHERE id = ?", (occurred, meeting_id)
            )
            _notify_invitation(
                conn,
                user_ids=additions,
                meeting_id=meeting_id,
                title=fresh["title"],
                start_time=fresh["start_time"],
                organizer_name=actor["name"],
                occurred_at=occurred,
            )
    return _build_detail(conn, meeting_id, actor, current)


def remove_participant(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    meeting_id: int,
    user_id: int,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    current = _as_now(now)
    occurred = utc_from_local(current)
    meeting = _get_raw_meeting(conn, meeting_id)
    _ensure_can_manage(conn, actor, meeting)
    if meeting["status"] == "cancelled":
        raise conflict("MEETING_CANCELLED", "已取消的会议不能调整参会人员")
    exists = conn.execute(
        "SELECT 1 FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
        (meeting_id, user_id),
    ).fetchone()
    if exists is None:
        raise not_found("该员工不在本场会议的参会名单中")
    with transaction(conn, immediate=True):
        conn.execute(
            "DELETE FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
            (meeting_id, user_id),
        )
        conn.execute(
            "UPDATE meetings SET updated_at = ? WHERE id = ?", (occurred, meeting_id)
        )
    return _build_detail(conn, meeting_id, actor, current)


def check_in(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    data: Any,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    payload = require_object(data)
    code = security.normalize_check_in_code(payload.get("code"))
    if not code:
        raise validation_error("请输入签到码")
    current = _as_now(now)
    occurred = utc_from_local(current)
    with transaction(conn, immediate=True):
        meeting = conn.execute(
            "SELECT * FROM meetings WHERE check_in_code = ?", (code,)
        ).fetchone()
        if meeting is None:
            raise ApiError(400, "CHECK_IN_CODE_INVALID", "签到码不正确，请核对后重新输入")
        meeting_id = int(meeting["id"])
        if meeting["status"] == "cancelled":
            raise conflict("MEETING_CANCELLED", "该会议已取消，无法签到")
        participation = conn.execute(
            "SELECT invitation_status FROM meeting_participants WHERE meeting_id = ? AND user_id = ?",
            (meeting_id, actor["id"]),
        ).fetchone()
        if participation is None:
            raise ApiError(403, "NOT_INVITED", "您不在本场会议的参会名单中，无法签到")
        if participation["invitation_status"] != "accepted":
            raise ApiError(
                403,
                "NOT_ACCEPTED",
                "仅已接受会议邀请的参会人员可以签到，请先确认参会",
            )
        existing = conn.execute(
            "SELECT check_in_at FROM attendances WHERE meeting_id = ? AND user_id = ?",
            (meeting_id, actor["id"]),
        ).fetchone()
        if existing is not None:
            raise conflict(
                "ALREADY_CHECKED_IN",
                "您已完成本场会议的签到，不能重复签到",
                {"check_in_at": existing["check_in_at"]},
            )
        start_dt = datetime.strptime(meeting["start_time"], "%Y-%m-%dT%H:%M:%S")
        opens_at = to_local_str(start_dt - timedelta(minutes=CHECK_IN_OPEN_MINUTES))
        now_s = to_local_str(current)
        if now_s < opens_at:
            raise conflict(
                "CHECK_IN_NOT_OPEN",
                f"签到尚未开放，将于 {_human_time(opens_at)} 开始签到",
                {"opens_at": opens_at},
            )
        if now_s >= meeting["end_time"]:
            raise conflict(
                "CHECK_IN_CLOSED",
                "会议已结束，签到通道已关闭",
                {"closes_at": meeting["end_time"]},
            )
        conn.execute(
            "INSERT INTO attendances(meeting_id, user_id, check_in_at) VALUES (?, ?, ?)",
            (meeting_id, actor["id"], occurred),
        )
    return {
        "ok": True,
        "message": f"签到成功，欢迎参加《{meeting['title']}》",
        "meeting_id": meeting_id,
        "meeting_title": meeting["title"],
        "check_in_at": occurred,
    }
