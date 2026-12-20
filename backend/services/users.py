"""用户、登录会话与账号管理。"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from .. import security
from ..config import TOKEN_TTL_HOURS
from ..db import transaction
from ..errors import ApiError, conflict, forbidden, not_found, validation_error
from ..timeutil import utc_now_iso
from .common import (
    get_bool,
    get_int,
    get_text,
    like_pattern,
    parse_int_value,
    placeholders,
    require_admin,
    require_object,
    unique_in_order,
)

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{2,32}$")
_EMPLOYEE_NO_RE = re.compile(r"^[A-Za-z0-9_.-]{2,32}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-\s()]{0,30}$")

_PUBLIC_COLUMNS = """
    u.id, u.username, u.employee_no, u.name, u.role, u.department_id,
    d.name AS department_name, u.title, u.email, u.phone, u.is_active,
    u.last_login_at, u.created_at, u.updated_at
"""


def serialize_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    data = dict(row)
    data["is_active"] = bool(data.get("is_active", 0))
    return data


def _fetch_public(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute(
        f"""SELECT {_PUBLIC_COLUMNS}
            FROM users u LEFT JOIN departments d ON d.id = u.department_id
            WHERE u.id = ?""",
        (user_id,),
    ).fetchone()


def get_user(conn: sqlite3.Connection, user_id: int) -> sqlite3.Row | None:
    return conn.execute(
        f"""SELECT {_PUBLIC_COLUMNS}
            FROM users u LEFT JOIN departments d ON d.id = u.department_id
            WHERE u.id = ?""",
        (user_id,),
    ).fetchone()


def _validate_password(password: Any) -> str:
    problem = security.password_problem(password)
    if problem:
        raise validation_error(problem)
    return password


def _ensure_department(conn: sqlite3.Connection, department_id: int | None) -> None:
    if department_id is None:
        return
    exists = conn.execute("SELECT 1 FROM departments WHERE id = ?", (department_id,)).fetchone()
    if not exists:
        raise validation_error("所选部门不存在")


def _check_contact(email: str, phone: str) -> None:
    if email and not _EMAIL_RE.match(email):
        raise validation_error("邮箱格式不正确")
    if phone and not _PHONE_RE.match(phone):
        raise validation_error("联系电话格式不正确")


def _validate_common_profile(
    data: dict[str, Any],
    *,
    current: sqlite3.Row | None = None,
) -> dict[str, str]:
    name = get_text(data, "name", "姓名", required=True, max_len=50)
    title = get_text(data, "title", "职位", max_len=60)
    email = get_text(data, "email", "邮箱", max_len=100)
    phone = get_text(data, "phone", "联系电话", max_len=30)
    _check_contact(email, phone)
    if current is not None and not data.get("employee_no"):
        employee_no = current["employee_no"]
    else:
        employee_no = get_text(data, "employee_no", "工号", required=True, max_len=32)
        if not _EMPLOYEE_NO_RE.match(employee_no):
            raise validation_error("工号只能包含字母、数字、下划线、点和短横线")
    return {"name": name, "title": title, "email": email, "phone": phone, "employee_no": employee_no}


def login(conn: sqlite3.Connection, data: Any) -> dict[str, Any]:
    """校验账号密码并签发不透明访问令牌。"""
    payload = require_object(data)
    username = get_text(payload, "username", "账号", required=True, max_len=64)
    password = payload.get("password")
    if not isinstance(password, str) or not password:
        raise validation_error("密码不能为空")
    row = conn.execute(
        "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
        (username,),
    ).fetchone()
    if row is None or not security.verify_password(password, row["password_hash"]):
        raise ApiError(401, "INVALID_CREDENTIALS", "账号或密码错误")
    if not row["is_active"]:
        raise ApiError(403, "ACCOUNT_DISABLED", "账号已被禁用，请联系系统管理员")

    token = security.generate_session_token()
    token_hash = security.hash_session_token(token)
    now = datetime.now(timezone.utc)
    created = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    expires = (now + timedelta(hours=TOKEN_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with transaction(conn, immediate=True):
        conn.execute("DELETE FROM user_sessions WHERE expires_at <= ?", (created,))
        conn.execute(
            "INSERT INTO user_sessions(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, row["id"], created, expires),
        )
        conn.execute(
            "UPDATE users SET last_login_at = ?, updated_at = ? WHERE id = ?",
            (created, created, row["id"]),
        )
    user = _fetch_public(conn, row["id"])
    return {"token": token, "token_type": "Bearer", "expires_at": expires, "user": serialize_user(user)}


def get_session_user(conn: sqlite3.Connection, token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = security.hash_session_token(token)
    now = utc_now_iso()
    row = conn.execute(
        f"""SELECT {_PUBLIC_COLUMNS}, s.expires_at AS session_expires_at
            FROM user_sessions s
            JOIN users u ON u.id = s.user_id
            LEFT JOIN departments d ON d.id = u.department_id
            WHERE s.token_hash = ?""",
        (token_hash,),
    ).fetchone()
    if row is None:
        return None
    if row["session_expires_at"] <= now or not row["is_active"]:
        conn.execute("DELETE FROM user_sessions WHERE token_hash = ?", (token_hash,))
        return None
    user = serialize_user(row)
    user.pop("session_expires_at", None)
    return user


def logout(conn: sqlite3.Connection, token: str) -> None:
    conn.execute(
        "DELETE FROM user_sessions WHERE token_hash = ?",
        (security.hash_session_token(token),),
    )


def change_password(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    data: Any,
    current_token: str | None = None,
) -> None:
    payload = require_object(data)
    current_password = payload.get("current_password")
    new_password = payload.get("new_password")
    if not isinstance(current_password, str) or not current_password:
        raise validation_error("请输入当前密码")
    _validate_password(new_password)
    if current_password == new_password:
        raise validation_error("新密码不能与当前密码相同")
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (actor["id"],)).fetchone()
    if row is None:
        raise not_found("用户不存在")
    if not security.verify_password(current_password, row["password_hash"]):
        raise validation_error("当前密码不正确")
    new_hash = security.hash_password(new_password)
    now = utc_now_iso()
    with transaction(conn, immediate=True):
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (new_hash, now, actor["id"]),
        )
        if current_token:
            conn.execute(
                "DELETE FROM user_sessions WHERE user_id = ? AND token_hash <> ?",
                (actor["id"], security.hash_session_token(current_token)),
            )
        else:
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (actor["id"],))


def list_users(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    *,
    department_id: int | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    keyword: str | None = None,
    include_inactive: bool = False,
) -> list[dict[str, Any]]:
    """普通员工查询时强制只返回启用账号，避免泄露停用账号。"""
    where: list[str] = []
    params: list[Any] = []
    if actor.get("role") != "admin":
        where.append("u.is_active = 1")
    elif is_active is not None:
        where.append("u.is_active = ?")
        params.append(1 if is_active else 0)
    elif not include_inactive:
        where.append("u.is_active = 1")
    if department_id is not None:
        where.append("u.department_id = ?")
        params.append(department_id)
    if role in ("admin", "employee"):
        where.append("u.role = ?")
        params.append(role)
    if keyword:
        pattern = like_pattern(keyword)
        where.append(
            "(u.name LIKE ? ESCAPE '\\' OR u.username LIKE ? ESCAPE '\\' "
            "OR u.employee_no LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern, pattern])
    sql = (
        f"SELECT {_PUBLIC_COLUMNS} FROM users u "
        "LEFT JOIN departments d ON d.id = u.department_id"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY u.is_active DESC, CASE WHEN u.role='admin' THEN 0 ELSE 1 END, u.employee_no, u.id"
    return [serialize_user(row) for row in conn.execute(sql, params).fetchall()]


def create_user(conn: sqlite3.Connection, actor: dict[str, Any], data: Any) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    username = get_text(payload, "username", "登录账号", required=True, max_len=32)
    if not _USERNAME_RE.match(username):
        raise validation_error("登录账号只能包含字母、数字、下划线、点和短横线，长度 2–32 位")
    password = _validate_password(payload.get("password"))
    profile = _validate_common_profile(payload)
    role = get_text(payload, "role", "角色", default="employee", max_len=20)
    if role not in ("admin", "employee"):
        raise validation_error("用户角色只能为管理员或普通员工")
    department_id = get_int(payload, "department_id", "所属部门", required=(role == "employee"))
    _ensure_department(conn, department_id)
    if role == "employee" and department_id is None:
        raise validation_error("普通员工必须归属一个部门")
    password_hash = security.hash_password(password)
    now = utc_now_iso()
    try:
        with transaction(conn, immediate=True):
            cursor = conn.execute(
                """INSERT INTO users
                   (username, employee_no, name, password_hash, role, department_id,
                    title, email, phone, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (
                    username,
                    profile["employee_no"],
                    profile["name"],
                    password_hash,
                    role,
                    department_id,
                    profile["title"],
                    profile["email"],
                    profile["phone"],
                    now,
                    now,
                ),
            )
            new_id = int(cursor.lastrowid)
    except sqlite3.IntegrityError as exc:
        text = str(exc).lower()
        if "username" in text:
            raise conflict("DUPLICATE_USERNAME", "登录账号已存在") from exc
        if "employee_no" in text:
            raise conflict("DUPLICATE_EMPLOYEE_NO", "工号已存在") from exc
        if "email" in text:
            raise conflict("DUPLICATE_EMAIL", "邮箱已被其他账号使用") from exc
        raise
    return serialize_user(_fetch_public(conn, new_id))


def update_user(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    user_id: int,
    data: Any,
) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    current = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if current is None:
        raise not_found("员工账号不存在")
    profile = _validate_common_profile(payload, current=current)
    if "department_id" in payload:
        department_id = get_int(payload, "department_id", "所属部门", required=False)
    else:
        department_id = current["department_id"]
    if current["role"] == "employee" and department_id is None:
        raise validation_error("普通员工必须归属一个部门")
    _ensure_department(conn, department_id)
    now = utc_now_iso()
    try:
        with transaction(conn, immediate=True):
            conn.execute(
                """UPDATE users
                   SET name = ?, employee_no = ?, department_id = ?, title = ?,
                       email = ?, phone = ?, updated_at = ?
                   WHERE id = ?""",
                (
                    profile["name"],
                    profile["employee_no"],
                    department_id,
                    profile["title"],
                    profile["email"],
                    profile["phone"],
                    now,
                    user_id,
                ),
            )
    except sqlite3.IntegrityError as exc:
        text = str(exc).lower()
        if "employee_no" in text:
            raise conflict("DUPLICATE_EMPLOYEE_NO", "工号已存在") from exc
        if "email" in text:
            raise conflict("DUPLICATE_EMAIL", "邮箱已被其他账号使用") from exc
        raise
    return serialize_user(_fetch_public(conn, user_id))


def set_user_active(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    user_id: int,
    data: Any,
) -> dict[str, Any]:
    require_admin(actor)
    payload = require_object(data)
    active = get_bool(payload, "is_active")
    target = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if target is None:
        raise not_found("员工账号不存在")
    if user_id == actor["id"] and not active:
        raise conflict("CANNOT_DISABLE_SELF", "不能禁用当前登录的管理员账号")
    with transaction(conn, immediate=True):
        if not active and target["role"] == "admin":
            other_admins = conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role='admin' AND is_active=1 AND id <> ?",
                (user_id,),
            ).fetchone()["n"]
            if other_admins == 0:
                raise conflict("LAST_ADMIN", "系统至少需要保留一名启用中的管理员")
        now = utc_now_iso()
        conn.execute(
            "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
            (1 if active else 0, now, user_id),
        )
        if not active:
            conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
    return serialize_user(_fetch_public(conn, user_id))


def reset_password(
    conn: sqlite3.Connection,
    actor: dict[str, Any],
    user_id: int,
    data: Any,
) -> None:
    require_admin(actor)
    payload = require_object(data)
    if conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
        raise not_found("员工账号不存在")
    new_password = _validate_password(payload.get("new_password"))
    new_hash = security.hash_password(new_password)
    with transaction(conn, immediate=True):
        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (new_hash, utc_now_iso(), user_id),
        )
        conn.execute("DELETE FROM user_sessions WHERE user_id = ?", (user_id,))
