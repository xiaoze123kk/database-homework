"""HTTP 接口集成测试：真实启动服务，通过 HTTP 走完整业务链路。"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from pathlib import Path
from typing import Any

from backend.api import create_server
from backend.db import connect, init_database
from backend.seed import seed_database
from backend.timeutil import now_local, to_local_str


class ApiClient:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url
        self.token: str | None = None

    def request(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        token: str | None | bool = True,
        raw_body: bytes | None = None,
    ) -> tuple[int, dict[str, Any], dict[str, str]]:
        data: bytes | None = None
        headers = {"Accept": "application/json"}
        if raw_body is not None:
            data = raw_body
            headers["Content-Type"] = "application/json"
        elif body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token is True:
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
        elif isinstance(token, str):
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                raw = response.read()
                payload = json.loads(raw.decode("utf-8")) if raw else {}
                return response.status, payload, dict(response.headers)
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except Exception:  # noqa: BLE001
                payload = {"raw": raw.decode("utf-8", errors="replace")}
            return error.code, payload, dict(error.headers)

    def login(self, username: str, password: str) -> dict[str, Any]:
        status, payload, _ = self.request(
            "POST", "/api/auth/login", {"username": username, "password": password}, token=None
        )
        if status != 200:
            raise AssertionError(f"login failed: {status} {payload}")
        self.token = payload["token"]
        return payload["user"]


class ApiIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("MEETING_DB_PATH")
        self.db_path = Path(self._tmp.name) / "api.db"
        init_database(self.db_path, seed=False)
        conn = connect(self.db_path)
        try:
            seed_database(conn, now_local())
        finally:
            conn.close()
        self.server = create_server("127.0.0.1", 0, db_path=self.db_path)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.http = ApiClient(self.base_url)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self._old_db is None:
            os.environ.pop("MEETING_DB_PATH", None)
        else:
            os.environ["MEETING_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_health_auth_errors_and_protected_routes(self) -> None:
        status, payload, _ = self.http.request("GET", "/api/health", token=None)
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        status, payload, _ = self.http.request("GET", "/api/dashboard", token=None)
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"]["code"], "UNAUTHENTICATED")
        status, payload, _ = self.http.request(
            "POST", "/api/auth/login", {"username": "admin", "password": "bad"}, token=None
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"]["code"], "INVALID_CREDENTIALS")
        status, payload, _ = self.http.request(
            "POST", "/api/auth/login", {"username": "hejun", "password": "Emp@123456"}, token=None
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["code"], "ACCOUNT_DISABLED")
        status, payload, _ = self.http.request("GET", "/api/meetings", token="not-a-real-token")
        self.assertEqual(status, 401)
        status, payload, _ = self.http.request("GET", "/api/nope")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "NOT_FOUND")
        self.http.login("zhangwei", "Emp@123456")
        status, payload, _ = self.http.request("PATCH", "/api/meetings")
        self.assertEqual(status, 405)
        self.assertEqual(payload["error"]["code"], "METHOD_NOT_ALLOWED")
        status, payload, _ = self.http.request(
            "POST", "/api/auth/login", raw_body=b"{not-json", token=None
        )
        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "INVALID_JSON")
        status, payload, _ = self.http.request("GET", "/api/statistics/overview")
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"]["code"], "FORBIDDEN")

    def test_full_meeting_invitation_reschedule_checkin_and_notifications_flow(self) -> None:
        organizer = self.http
        org_user = organizer.login("zhangwei", "Emp@123456")
        self.assertEqual(org_user["name"], "张伟")
        status, me_payload, _ = organizer.request("GET", "/api/auth/me")
        self.assertEqual(status, 200)
        self.assertNotIn("password_hash", str(me_payload))
        status, dash, _ = organizer.request("GET", "/api/dashboard")
        self.assertEqual(status, 200)
        self.assertEqual(dash["role"], "employee")
        self.assertGreaterEqual(dash["summary"]["pending_invitation_count"], 1)
        self.assertTrue(any(item["can_check_in"] for item in dash["next_meetings"]))

        # 准备一场即将开始的会议（签到窗口立即开放）
        status, users_payload, _ = organizer.request("GET", "/api/users")
        self.assertEqual(status, 200)
        user_ids = {u["username"]: u["id"] for u in users_payload["items"]}
        self.assertNotIn("hejun", user_ids)
        start = (now_local() + timedelta(minutes=20)).replace(second=0, microsecond=0)
        end = start + timedelta(minutes=60)
        payload = {
            "title": "HTTP 集成测试会议",
            "content": "验证会议完整流程",
            "agenda": "1. 创建\n2. 邀请\n3. 签到",
            "start_time": to_local_str(start),
            "end_time": to_local_str(end),
            "room_id": 4,
            "invitee_ids": [user_ids["lina"]],
        }
        status, created, _ = organizer.request("POST", "/api/meetings", payload)
        self.assertEqual(status, 201, created)
        meeting_id = created["id"]
        code = created["check_in_code"]
        self.assertTrue(code)
        self.assertEqual(created["participants"][0]["invitation_status"], "pending")

        # 同一会议室同一时段再次创建被拒绝
        status, clash, _ = organizer.request("POST", "/api/meetings", payload | {"title": "重复预约"})
        self.assertEqual(status, 409)
        self.assertEqual(clash["error"]["code"], "ROOM_CONFLICT")

        # 被邀请人查看详情（无签到码）、接受邀请
        invitee = ApiClient(self.base_url)
        invitee.login("lina", "Emp@123456")
        status, detail, _ = invitee.request("GET", f"/api/meetings/{meeting_id}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["my_invitation_status"], "pending")
        self.assertIsNone(detail["check_in_code"])
        self.assertNotIn("check_in_code", detail["participants"][0])
        self.assertFalse(detail["permissions"]["can_check_in"])
        status, responded, _ = invitee.request(
            "POST", f"/api/meetings/{meeting_id}/respond", {"status": "accepted"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(responded["my_invitation_status"], "accepted")
        self.assertTrue(responded["permissions"]["can_check_in"])

        # 组织者只修改文字，不重置确认
        status, text_updated, _ = organizer.request(
            "PUT", f"/api/meetings/{meeting_id}", {"title": "HTTP 集成测试会议（更新）"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(text_updated["participants"][0]["invitation_status"], "accepted")

        # 修改结束时间，受邀人确认状态被重置并收到重新确认通知
        status, updated, _ = organizer.request(
            "PUT", f"/api/meetings/{meeting_id}", {"end_time": to_local_str(end + timedelta(minutes=10))}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["participants"][0]["invitation_status"], "pending")
        self.assertEqual(updated["start_time"], to_local_str(start))
        self.assertIsNone(updated["participants"][0]["responded_at"])
        # 签到码保持不变
        self.assertEqual(updated["check_in_code"], code)

        status, notes, _ = invitee.request("GET", "/api/notifications")
        self.assertEqual(status, 200)
        self.assertEqual(notes["items"][0]["type"], "meeting_updated")
        self.assertFalse(notes["items"][0]["is_read"])
        note_id = notes["items"][0]["id"]
        status, marked, _ = invitee.request("POST", f"/api/notifications/{note_id}/read")
        self.assertEqual(status, 200)
        self.assertEqual(marked["unread_count"], notes["unread_count"] - 1)

        # 重新接受后使用签到码签到；重复签到被拒绝
        status, _, _ = invitee.request(
            "POST", f"/api/meetings/{meeting_id}/respond", {"status": "accepted"}
        )
        self.assertEqual(status, 200)
        status, checked, _ = invitee.request("POST", "/api/check-ins", {"code": code.lower()})
        self.assertEqual(status, 200, checked)
        self.assertTrue(checked["ok"])
        status, duplicate, _ = invitee.request("POST", "/api/check-ins", {"code": code})
        self.assertEqual(status, 409)
        self.assertEqual(duplicate["error"]["code"], "ALREADY_CHECKED_IN")

        # 组织者可见签到情况与签到码；未受邀员工不可访问
        status, org_detail, _ = organizer.request("GET", f"/api/meetings/{meeting_id}")
        self.assertEqual(status, 200)
        self.assertEqual(org_detail["checked_in_count"], 1)
        self.assertEqual(org_detail["check_in_code"], code)
        self.assertTrue(org_detail["participants"][0]["checked_in"])
        outsider = ApiClient(self.base_url)
        outsider.login("wugang", "Emp@123456")
        status, _, _ = outsider.request("GET", f"/api/meetings/{meeting_id}")
        self.assertEqual(status, 403)

        # 取消会议：保留参会记录、释放会议室、发送取消通知
        status, cancelled, _ = organizer.request("POST", f"/api/meetings/{meeting_id}/cancel")
        self.assertEqual(status, 200)
        self.assertEqual(cancelled["state"], "cancelled")
        self.assertEqual(len(cancelled["participants"]), 1)
        status, replacement, _ = organizer.request(
            "POST", "/api/meetings", payload | {"title": "取消后释放会议室"}
        )
        self.assertEqual(status, 201, replacement)

        # 管理员统计、用户管理与原会议权限
        admin = ApiClient(self.base_url)
        admin.login("admin", "Admin@123456")
        status, stats, _ = admin.request("GET", "/api/statistics/overview")
        self.assertEqual(status, 200)
        self.assertEqual(stats["summary"]["total_meetings"], 13)
        self.assertGreater(stats["checkin"]["checked_in"], 0)
        status, overview_users, _ = admin.request("GET", "/api/users?include_inactive=1")
        self.assertTrue(any(u["username"] == "hejun" and not u["is_active"] for u in overview_users["items"]))
        status, new_user, _ = admin.request(
            "POST",
            "/api/users",
            {
                "username": "apitest",
                "employee_no": "E9001",
                "name": "接口测试",
                "department_id": 1,
                "password": "ApiTest@123",
            },
        )
        self.assertEqual(status, 201, new_user)
        status, disabled, _ = admin.request(
            "PATCH", f"/api/users/{new_user['id']}/status", {"is_active": False}
        )
        self.assertEqual(status, 200)
        self.assertFalse(disabled["is_active"])
        status, _, _ = admin.request("GET", "/api/meetings?scope=all")
        self.assertEqual(status, 200)
        status, _, _ = admin.request("GET", "/api/rooms?include_inactive=1")
        self.assertEqual(status, 200)
        status, _, _ = admin.request("POST", "/api/auth/logout")
        self.assertEqual(status, 200)
        status, _, _ = admin.request("GET", "/api/dashboard")
        self.assertEqual(status, 401)

    def test_room_availability_and_minutes_http_contracts(self) -> None:
        self.http.login("zhangwei", "Emp@123456")
        status, availability, _ = self.http.request(
            "GET",
            "/api/rooms/availability?start_time=2030-01-01T10:00&end_time=2030-01-01T11:00",
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(availability["items"]), 4)
        self.assertTrue(all(room["available"] for room in availability["items"]))
        status, rooms_payload, _ = self.http.request("GET", "/api/rooms")
        self.assertEqual(status, 200)
        self.assertEqual(len(rooms_payload["items"]), 4)
        # 组织者可查看自己历史会议纪要
        status, history, _ = self.http.request("GET", "/api/meetings?scope=organized&state=ended")
        self.assertEqual(status, 200)
        with_minutes = next(item for item in history["items"] if item["has_minutes"])
        status, detail, _ = self.http.request("GET", f"/api/meetings/{with_minutes['id']}")
        self.assertEqual(status, 200)
        self.assertTrue(detail["permissions"]["can_edit_minutes"])
        self.assertGreaterEqual(len(detail["minutes"]["action_items"]), 1)
        status, saved, _ = self.http.request(
            "PUT",
            f"/api/meetings/{with_minutes['id']}/minutes",
            {
                "content": "HTTP 更新纪要",
                "discussion": "讨论",
                "conclusions": "结论",
                "action_items": [{"content": "待办一", "owner_id": detail["organizer_id"]}],
            },
        )
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved["content"], "HTTP 更新纪要")
        # 尚未结束的会议不可写纪要
        status, upcoming, _ = self.http.request("GET", "/api/meetings?scope=organized&state=upcoming")
        self.assertEqual(status, 200)
        self.assertTrue(upcoming["items"])
        status, error_payload, _ = self.http.request(
            "PUT",
            f"/api/meetings/{upcoming['items'][0]['id']}/minutes",
            {"content": "太早", "discussion": "", "conclusions": "", "action_items": []},
        )
        self.assertEqual(status, 409, error_payload)

if __name__ == "__main__":
    unittest.main()
