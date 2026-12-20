"""基于 Python 标准库的 RESTful HTTP 服务。

不依赖第三方 Web 框架，便于课程实验环境直接运行；同时提供生产构建后的
React 静态资源托管，前后端同源部署。
"""

from __future__ import annotations

import json
import mimetypes
import re
import sqlite3
import traceback
import urllib.parse
from contextlib import closing
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .config import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    FRONTEND_DIST,
    MAX_BODY_BYTES,
    allowed_origins,
    database_path,
)
from .db import connect, init_database
from .errors import ApiError, bad_request, not_found, validation_error
from .services import meetings, minutes, notifications, organization, rooms, statistics, users
from .services.common import get_bool, parse_int_value
from .timeutil import now_local, to_local_str, utc_now_iso

RouteHandler = Callable[["RequestContext"], Any]


@dataclass
class Route:
    method: str
    pattern: re.Pattern[str]
    handler: RouteHandler
    auth: bool = True


ROUTES: list[Route] = []


def route(method: str, pattern: str, *, auth: bool = True) -> Callable[[RouteHandler], RouteHandler]:
    def decorator(func: RouteHandler) -> RouteHandler:
        ROUTES.append(Route(method, re.compile(f"^{pattern}$"), func, auth))
        return func

    return decorator


@dataclass
class RequestContext:
    conn: sqlite3.Connection
    user: dict[str, Any] | None
    token: str | None
    params: tuple[str, ...]
    query: dict[str, list[str]]
    body: Any

    def q(self, name: str, default: str | None = None) -> str | None:
        values = self.query.get(name)
        if not values:
            return default
        value = values[0]
        return value if value != "" else default

    def q_int(self, name: str, default: int | None = None) -> int | None:
        raw = self.q(name)
        if raw is None:
            return default
        return parse_int_value(raw, name)

    def q_bool(self, name: str) -> bool:
        raw = self.q(name)
        return raw is not None and raw.lower() in ("1", "true", "yes", "on")


def _param(ctx: RequestContext, index: int) -> int:
    return int(ctx.params[index])


# ------------------------------------------------------------------
# 健康检查与认证
# ------------------------------------------------------------------


@route("GET", r"/api/health", auth=False)
def health(ctx: RequestContext) -> dict[str, Any]:
    ctx.conn.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "service": "huixu-meeting-api",
        "version": __version__,
        "server_now": to_local_str(now_local()),
        "server_utc": utc_now_iso(),
    }


@route("POST", r"/api/auth/login", auth=False)
def login(ctx: RequestContext) -> dict[str, Any]:
    return users.login(ctx.conn, ctx.body)


@route("POST", r"/api/auth/logout")
def logout(ctx: RequestContext) -> dict[str, Any]:
    users.logout(ctx.conn, ctx.token or "")
    return {"ok": True}


@route("GET", r"/api/auth/me")
def me(ctx: RequestContext) -> dict[str, Any]:
    return {
        "user": ctx.user,
        "unread_notifications": notifications.unread_count(ctx.conn, ctx.user["id"]),
        "server_now": to_local_str(now_local()),
    }


@route("POST", r"/api/auth/change-password")
def change_password(ctx: RequestContext) -> dict[str, Any]:
    users.change_password(ctx.conn, ctx.user, ctx.body, ctx.token)
    return {"ok": True, "message": "密码修改成功"}


# ------------------------------------------------------------------
# 部门与员工
# ------------------------------------------------------------------


@route("GET", r"/api/departments")
def list_departments(ctx: RequestContext) -> dict[str, Any]:
    return {"items": organization.list_departments(ctx.conn)}


@route("POST", r"/api/departments")
def create_department(ctx: RequestContext) -> tuple[int, Any]:
    return 201, organization.create_department(ctx.conn, ctx.user, ctx.body)


@route("GET", r"/api/departments/(\d+)")
def get_department(ctx: RequestContext) -> dict[str, Any]:
    department_id = _param(ctx, 0)
    department = organization.get_department(ctx.conn, department_id)
    employee_list = users.list_users(
        ctx.conn,
        ctx.user,
        department_id=department_id,
        include_inactive=(ctx.user or {}).get("role") == "admin",
    )
    return {"department": department, "employees": employee_list}


@route("PUT", r"/api/departments/(\d+)")
def update_department(ctx: RequestContext) -> dict[str, Any]:
    return organization.update_department(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("GET", r"/api/users")
def list_users(ctx: RequestContext) -> dict[str, Any]:
    role = ctx.q("role")
    raw_active = ctx.q("is_active")
    is_active = None
    if raw_active is not None:
        if raw_active not in ("0", "1"):
            raise validation_error("is_active 只能为 0 或 1")
        is_active = raw_active == "1"
    return {
        "items": users.list_users(
            ctx.conn,
            ctx.user,
            department_id=ctx.q_int("department_id"),
            role=role,
            is_active=is_active,
            keyword=ctx.q("keyword"),
            include_inactive=ctx.q_bool("include_inactive"),
        )
    }


@route("POST", r"/api/users")
def create_user(ctx: RequestContext) -> tuple[int, Any]:
    return 201, users.create_user(ctx.conn, ctx.user, ctx.body)


@route("PUT", r"/api/users/(\d+)")
def update_user(ctx: RequestContext) -> dict[str, Any]:
    return users.update_user(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("PATCH", r"/api/users/(\d+)/status")
def set_user_status(ctx: RequestContext) -> dict[str, Any]:
    return users.set_user_active(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("POST", r"/api/users/(\d+)/reset-password")
def reset_user_password(ctx: RequestContext) -> dict[str, Any]:
    users.reset_password(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)
    return {"ok": True, "message": "密码已重置，该账号的现有登录会话已失效"}


# ------------------------------------------------------------------
# 会议室
# ------------------------------------------------------------------


@route("GET", r"/api/rooms/availability")
def room_availability(ctx: RequestContext) -> dict[str, Any]:
    start_time = ctx.q("start_time")
    end_time = ctx.q("end_time")
    if not start_time or not end_time:
        raise validation_error("请提供开始时间和结束时间")
    items = rooms.availability(
        ctx.conn,
        ctx.user,
        start_time=start_time,
        end_time=end_time,
        exclude_meeting_id=ctx.q_int("exclude_meeting_id"),
    )
    return {"items": items}


@route("GET", r"/api/rooms")
def list_rooms(ctx: RequestContext) -> dict[str, Any]:
    return {
        "items": rooms.list_rooms(
            ctx.conn, ctx.user, include_inactive=ctx.q_bool("include_inactive")
        )
    }


@route("POST", r"/api/rooms")
def create_room(ctx: RequestContext) -> tuple[int, Any]:
    return 201, rooms.create_room(ctx.conn, ctx.user, ctx.body)


@route("PUT", r"/api/rooms/(\d+)")
def update_room(ctx: RequestContext) -> dict[str, Any]:
    return rooms.update_room(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("GET", r"/api/rooms/(\d+)/schedule")
def room_schedule(ctx: RequestContext) -> dict[str, Any]:
    return rooms.room_schedule(
        ctx.conn,
        ctx.user,
        _param(ctx, 0),
        from_date=ctx.q("from"),
        to_date=ctx.q("to"),
    )


# ------------------------------------------------------------------
# 会议、参会人员、邀请回复
# ------------------------------------------------------------------


@route("GET", r"/api/meetings")
def list_meetings(ctx: RequestContext) -> dict[str, Any]:
    return meetings.list_meetings(
        ctx.conn,
        ctx.user,
        scope=ctx.q("scope", "all") or "all",
        state=ctx.q("state"),
        keyword=ctx.q("keyword"),
        room_id=ctx.q_int("room_id"),
        department_id=ctx.q_int("department_id"),
        date_from=ctx.q("from"),
        date_to=ctx.q("to"),
        page=ctx.q_int("page", 1) or 1,
        page_size=ctx.q_int("page_size", 8) or 8,
    )


@route("POST", r"/api/meetings")
def create_meeting(ctx: RequestContext) -> tuple[int, Any]:
    return 201, meetings.create_meeting(ctx.conn, ctx.user, ctx.body)


@route("GET", r"/api/meetings/(\d+)")
def get_meeting(ctx: RequestContext) -> dict[str, Any]:
    return meetings.get_meeting_detail(ctx.conn, ctx.user, _param(ctx, 0))


@route("PUT", r"/api/meetings/(\d+)")
def update_meeting(ctx: RequestContext) -> dict[str, Any]:
    return meetings.update_meeting(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("POST", r"/api/meetings/(\d+)/cancel")
def cancel_meeting(ctx: RequestContext) -> dict[str, Any]:
    return meetings.cancel_meeting(ctx.conn, ctx.user, _param(ctx, 0))


@route("POST", r"/api/meetings/(\d+)/respond")
def respond_invitation(ctx: RequestContext) -> dict[str, Any]:
    return meetings.respond_invitation(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("POST", r"/api/meetings/(\d+)/participants")
def add_participants(ctx: RequestContext) -> dict[str, Any]:
    return meetings.add_participants(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


@route("DELETE", r"/api/meetings/(\d+)/participants/(\d+)")
def remove_participant(ctx: RequestContext) -> dict[str, Any]:
    return meetings.remove_participant(ctx.conn, ctx.user, _param(ctx, 0), _param(ctx, 1))


@route("POST", r"/api/check-ins")
def check_in(ctx: RequestContext) -> dict[str, Any]:
    return meetings.check_in(ctx.conn, ctx.user, ctx.body)


# ------------------------------------------------------------------
# 会议纪要
# ------------------------------------------------------------------


@route("GET", r"/api/meetings/(\d+)/minutes")
def get_minutes(ctx: RequestContext) -> dict[str, Any]:
    return minutes.get_minutes(ctx.conn, ctx.user, _param(ctx, 0))


@route("PUT", r"/api/meetings/(\d+)/minutes")
def save_minutes(ctx: RequestContext) -> dict[str, Any]:
    return minutes.save_minutes(ctx.conn, ctx.user, _param(ctx, 0), ctx.body)


# ------------------------------------------------------------------
# 通知、仪表盘、统计
# ------------------------------------------------------------------


@route("GET", r"/api/notifications")
def list_notifications(ctx: RequestContext) -> dict[str, Any]:
    return notifications.list_notifications(
        ctx.conn, ctx.user, unread_only=ctx.q_bool("unread_only")
    )


@route("POST", r"/api/notifications/read-all")
def read_all_notifications(ctx: RequestContext) -> dict[str, Any]:
    return notifications.mark_all_read(ctx.conn, ctx.user)


@route("POST", r"/api/notifications/(\d+)/read")
def read_notification(ctx: RequestContext) -> dict[str, Any]:
    return notifications.mark_read(ctx.conn, ctx.user, _param(ctx, 0))


@route("GET", r"/api/dashboard")
def dashboard(ctx: RequestContext) -> dict[str, Any]:
    return statistics.dashboard(ctx.conn, ctx.user)


@route("GET", r"/api/statistics/overview")
def statistics_overview(ctx: RequestContext) -> dict[str, Any]:
    return statistics.overview(
        ctx.conn, ctx.user, date_from=ctx.q("from"), date_to=ctx.q("to")
    )


# ------------------------------------------------------------------
# HTTP 层
# ------------------------------------------------------------------


class MeetingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class MeetingRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "HuixuMeeting/1.0"
    sys_version = ""

    # --------------------------------------------------------------
    # 基础响应工具
    # --------------------------------------------------------------
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # 由 _handle 输出简洁的请求日志，屏蔽默认 stderr 噪音
        return

    def _cors_headers(self) -> dict[str, str]:
        origin = self.headers.get("Origin")
        if origin and origin in allowed_origins():
            return {
                "Access-Control-Allow-Origin": origin,
                "Vary": "Origin",
                "Access-Control-Allow-Headers": "Authorization, Content-Type",
                "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
            }
        return {}

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
        *,
        head_only: bool = False,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if not head_only and self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(
        self,
        status: int,
        payload: Any,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = self._cors_headers()
        if extra_headers:
            headers.update(extra_headers)
        self._send_bytes(status, body, "application/json; charset=utf-8", headers)

    # --------------------------------------------------------------
    # 请求入口
    # --------------------------------------------------------------
    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        for key, value in self._cors_headers().items():
            self.send_header(key, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._handle("PUT")

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle("PATCH")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")

    def _read_body(self) -> Any:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return None
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise bad_request("INVALID_CONTENT_LENGTH", "请求体长度无效") from exc
        if length < 0:
            raise bad_request("INVALID_CONTENT_LENGTH", "请求体长度无效")
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", "请求体过大")
        if length == 0:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise bad_request("INVALID_JSON", "请求体不是有效的 JSON") from exc

    def _handle(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path or "/"
        if len(path) > 1:
            path = path.rstrip("/")
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        try:
            if method == "GET" and not path.startswith("/api"):
                self._serve_static(path, head_only=self.command == "HEAD")
                return
            matched: tuple[Route, re.Match[str]] | None = None
            path_exists = False
            for candidate in ROUTES:
                m = candidate.pattern.match(path)
                if m is None:
                    continue
                path_exists = True
                if candidate.method == method:
                    matched = (candidate, m)
                    break
            if matched is None:
                if path_exists:
                    raise ApiError(405, "METHOD_NOT_ALLOWED", "该接口不支持当前请求方法")
                raise ApiError(404, "NOT_FOUND", "接口不存在")
            selected, match = matched
            body = self._read_body() if method in ("POST", "PUT", "PATCH", "DELETE") else None
            with closing(connect()) as conn:
                user: dict[str, Any] | None = None
                token: str | None = None
                if selected.auth:
                    auth_header = self.headers.get("Authorization", "")
                    if auth_header.lower().startswith("bearer "):
                        token = auth_header[7:].strip() or None
                    if not token:
                        raise ApiError(401, "UNAUTHENTICATED", "请先登录")
                    user = users.get_session_user(conn, token)
                    if user is None:
                        raise ApiError(401, "UNAUTHENTICATED", "登录状态已失效，请重新登录")
                ctx = RequestContext(
                    conn=conn,
                    user=user,
                    token=token,
                    params=match.groups(),
                    query=query,
                    body=body,
                )
                result = selected.handler(ctx)
            if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], int):
                status, payload = result
            else:
                status, payload = 200, result
            self._send_json(status, payload)
        except ApiError as exc:
            self._send_json(exc.status, exc.as_dict())
        except sqlite3.OperationalError as exc:
            if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                self._send_json(503, {"error": {"code": "DATABASE_BUSY", "message": "系统繁忙，请稍后重试"}})
            else:
                traceback.print_exc()
                self._send_json(500, {"error": {"code": "INTERNAL_ERROR", "message": "服务器内部错误"}})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self._send_json(500, {"error": {"code": "INTERNAL_ERROR", "message": "服务器内部错误"}})
            except (BrokenPipeError, ConnectionResetError):
                return

    # --------------------------------------------------------------
    # 前端静态文件托管（SPA fallback）
    # --------------------------------------------------------------
    def _serve_static(self, path: str, *, head_only: bool = False) -> None:
        dist = FRONTEND_DIST.resolve()
        index = dist / "index.html"
        if not index.exists():
            self._send_bytes(
                503,
                "前端尚未构建，请在 frontend 目录执行 pnpm install && pnpm build。".encode("utf-8"),
                "text/plain; charset=utf-8",
            )
            return
        decoded = urllib.parse.unquote(path)
        relative = decoded.lstrip("/")
        candidate = (dist / relative).resolve() if relative else index
        try:
            candidate.relative_to(dist)
            inside = True
        except ValueError:
            inside = False
        if not inside:
            self._send_bytes(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        if candidate.is_dir():
            candidate = candidate / "index.html"
        if not candidate.is_file():
            # 带扩展名的不存在文件直接 404；前端路由回退到 index.html
            if "." in Path(relative).name:
                self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                return
            candidate = index
        content_type, _ = mimetypes.guess_type(str(candidate))
        if candidate.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif candidate.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif candidate.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif candidate.suffix == ".svg":
            content_type = "image/svg+xml"
        if not content_type:
            content_type = "application/octet-stream"
        body = candidate.read_bytes()
        if candidate.name == "index.html":
            cache = "no-cache, no-store, must-revalidate"
        else:
            cache = "public, max-age=31536000, immutable" if "/assets/" in candidate.as_posix() else "public, max-age=3600"
        self._send_bytes(
            200,
            body,
            content_type,
            {"Cache-Control": cache},
            head_only=head_only,
        )


def run_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    *,
    db_path: str | Path | None = None,
) -> None:
    if db_path is not None:
        import os

        os.environ["MEETING_DB_PATH"] = str(db_path)
    db_file = database_path()
    if not db_file.exists():
        init_database(db_file, seed=True)
        print(f"[init] 已创建数据库并写入演示数据：{db_file}")
    server = MeetingHTTPServer((host, port), MeetingRequestHandler)
    print("=" * 62)
    print("  会序 · 企业内部会议管理系统")
    print(f"  访问地址：http://{host}:{port}")
    print(f"  数据文件：{db_file}")
    print("  演示账号：admin / Admin@123456     zhangwei / Emp@123456")
    print("  按 Ctrl+C 停止服务")
    print("=" * 62)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务...")
    finally:
        server.server_close()


def create_server(
    host: str = "127.0.0.1",
    port: int = 0,
    *,
    db_path: str | Path | None = None,
) -> MeetingHTTPServer:
    """供测试使用的工厂函数（port=0 自动分配空闲端口）。"""
    if db_path is not None:
        import os

        os.environ["MEETING_DB_PATH"] = str(db_path)
    return MeetingHTTPServer((host, port), MeetingRequestHandler)
