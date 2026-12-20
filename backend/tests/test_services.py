"""业务服务层测试：覆盖权限、冲突检测、事务规则、签到和纪要。"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from backend import security
from backend.db import connect, init_database
from backend.errors import ApiError
from backend.seed import seed_database
from backend.services import meetings, minutes, notifications, organization, rooms, statistics, users
from backend.timeutil import to_local_str, utc_from_local


class ServiceTestBase(unittest.TestCase):
    NOW = datetime(2026, 6, 10, 9, 0, 0)

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        init_database(self.db_path, seed=False)
        self.conn = connect(self.db_path)
        for name in ("产品研发部", "市场运营部", "财务部"):
            self.conn.execute("INSERT INTO departments(name) VALUES (?)", (name,))
        self.ids: dict[str, int] = {}
        self.ids["admin"] = self._insert_user("admin", "管理员", "admin", 1, "Admin@123456")
        self.ids["admin2"] = self._insert_user("admin2", "第二管理员", "admin", 1, "Admin@123456")
        self.ids["alice"] = self._insert_user("alice", "爱丽丝", "employee", 1, "Alice@123456")
        self.ids["bob"] = self._insert_user("bob", "鲍勃", "employee", 1, "Bob@123456")
        self.ids["carol"] = self._insert_user("carol", "卡罗尔", "employee", 2, "Carol@123456")
        self.ids["dave"] = self._insert_user("dave", "戴夫", "employee", 2, "Dave@123456")
        self.ids["erin"] = self._insert_user("erin", "艾琳", "employee", 2, "Erin@123456", active=0)
        self.conn.execute(
            "INSERT INTO rooms(name, location, capacity, description, is_active) VALUES (?,?,?,?,1)",
            ("星海会议室", "A 座 501", 10, "测试会议室"),
        )
        self.ids["room1"] = 1
        self.conn.execute(
            "INSERT INTO rooms(name, location, capacity, description, is_active) VALUES (?,?,?,?,1)",
            ("远航会议室", "A 座 608", 20, "测试会议室"),
        )
        self.ids["room2"] = 2
        self.conn.execute(
            "INSERT INTO rooms(name, location, capacity, description, is_active) VALUES (?,?,?,?,0)",
            ("停用会议室", "B 座 101", 4, "已停用"),
        )
        self.ids["room_inactive"] = 3

    def tearDown(self) -> None:
        self.conn.close()
        self._tmp.cleanup()

    def _insert_user(
        self,
        username: str,
        name: str,
        role: str,
        department_id: int,
        password: str,
        *,
        active: int = 1,
    ) -> int:
        cur = self.conn.execute(
            """INSERT INTO users(username, employee_no, name, password_hash, role, department_id,
                                 title, email, phone, is_active)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                username,
                "E" + username.upper(),
                name,
                security.hash_password(password, iterations=1000),
                role,
                department_id,
                "测试职位",
                f"{username}@test.example",
                "13800000000",
                active,
            ),
        )
        return int(cur.lastrowid)

    def actor(self, username: str) -> dict:
        row = self.conn.execute(
            """SELECT u.id, u.username, u.name, u.role, u.department_id, u.is_active,
                      d.name AS department_name
               FROM users u LEFT JOIN departments d ON d.id = u.department_id
               WHERE u.username = ?""",
            (username,),
        ).fetchone()
        data = dict(row)
        data["is_active"] = bool(data["is_active"])
        return data

    def make_meeting(
        self,
        *,
        organizer: str = "alice",
        title: str = "测试会议",
        start: datetime | None = None,
        end: datetime | None = None,
        room_id: int = 1,
        invitees: list[str] | None = None,
        departments: list[int] | None = None,
        now: datetime | None = None,
    ) -> dict:
        start = start or datetime(2026, 6, 11, 10, 0, 0)
        end = end or start + timedelta(hours=1)
        payload = {
            "title": title,
            "content": "会议内容",
            "agenda": "议程一\n议程二",
            "start_time": to_local_str(start),
            "end_time": to_local_str(end),
            "room_id": room_id,
            "invitee_ids": [self.ids[name] for name in (invitees or [])],
            "department_ids": departments or [],
        }
        return meetings.create_meeting(
            self.conn, self.actor(organizer), payload, now=now or self.NOW
        )

    def respond(self, username: str, meeting_id: int, answer: str, *, now: datetime | None = None) -> dict:
        return meetings.respond_invitation(
            self.conn,
            self.actor(username),
            meeting_id,
            {"status": answer},
            now=now or self.NOW,
        )

    def assertApiError(self, context, status: int, code: str) -> ApiError:  # noqa: N802
        exc = context.exception
        self.assertIsInstance(exc, ApiError)
        self.assertEqual(exc.status, status)
        self.assertEqual(exc.code, code)
        return exc


class AuthAndUserTests(ServiceTestBase):
    def test_login_session_logout_and_disabled_account(self) -> None:
        result = users.login(self.conn, {"username": "ALICE", "password": "Alice@123456"})
        self.assertEqual(result["user"]["username"], "alice")
        self.assertNotIn("password_hash", result["user"])
        token = result["token"]
        self.assertEqual(users.get_session_user(self.conn, token)["id"], self.ids["alice"])
        users.logout(self.conn, token)
        self.assertIsNone(users.get_session_user(self.conn, token))

        with self.assertRaises(ApiError) as ctx:
            users.login(self.conn, {"username": "alice", "password": "wrong"})
        self.assertApiError(ctx, 401, "INVALID_CREDENTIALS")
        with self.assertRaises(ApiError) as ctx:
            users.login(self.conn, {"username": "erin", "password": "Erin@123456"})
        self.assertApiError(ctx, 403, "ACCOUNT_DISABLED")

    def test_password_is_hashed_and_never_plaintext(self) -> None:
        row = self.conn.execute("SELECT password_hash FROM users WHERE id=?", (self.ids["alice"],)).fetchone()
        self.assertNotIn("Alice@123456", row["password_hash"])
        self.assertTrue(row["password_hash"].startswith("pbkdf2_sha256$"))
        self.assertTrue(security.verify_password("Alice@123456", row["password_hash"]))
        self.assertFalse(security.verify_password("wrong", row["password_hash"]))

    def test_admin_creates_and_updates_user_with_validation(self) -> None:
        created = users.create_user(
            self.conn,
            self.actor("admin"),
            {
                "username": "frank",
                "employee_no": "E100",
                "name": "弗兰克",
                "role": "employee",
                "department_id": 1,
                "title": "工程师",
                "email": "frank@test.example",
                "phone": "13812345678",
                "password": "Frank@123456",
            },
        )
        self.assertEqual(created["department_name"], "产品研发部")
        self.assertTrue(created["is_active"])
        # 非管理员不能创建
        with self.assertRaises(ApiError) as ctx:
            users.create_user(
                self.conn,
                self.actor("alice"),
                {"username": "hack", "employee_no": "E999", "name": "H", "department_id": 1, "password": "Hack@123456"},
            )
        self.assertApiError(ctx, 403, "FORBIDDEN")
        # 弱密码
        with self.assertRaises(ApiError) as ctx:
            users.create_user(
                self.conn,
                self.actor("admin"),
                {"username": "weak", "employee_no": "E101", "name": "弱密码", "department_id": 1, "password": "12345678"},
            )
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        # 普通员工必须有部门
        with self.assertRaises(ApiError) as ctx:
            users.create_user(
                self.conn,
                self.actor("admin"),
                {"username": "nodept", "employee_no": "E102", "name": "无部门", "password": "Nodept@123"},
            )
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        # 重复账号
        with self.assertRaises(ApiError) as ctx:
            users.create_user(
                self.conn,
                self.actor("admin"),
                {"username": "alice", "employee_no": "E103", "name": "重复", "department_id": 1, "password": "Alice@999"},
            )
        self.assertApiError(ctx, 409, "DUPLICATE_USERNAME")
        # 修改资料不影响密码和角色
        updated = users.update_user(
            self.conn,
            self.actor("admin"),
            created["id"],
            {"name": "弗兰克·王", "employee_no": "E100", "department_id": 2, "title": "高级工程师", "email": "", "phone": ""},
        )
        self.assertEqual(updated["name"], "弗兰克·王")
        self.assertEqual(updated["department_name"], "市场运营部")
        self.assertEqual(updated["role"], "employee")
        users.login(self.conn, {"username": "frank", "password": "Frank@123456"})

    def test_disable_user_invalidates_sessions_and_self_protection(self) -> None:
        session = users.login(self.conn, {"username": "alice", "password": "Alice@123456"})
        disabled = users.set_user_active(
            self.conn, self.actor("admin"), self.ids["alice"], {"is_active": False}
        )
        self.assertFalse(disabled["is_active"])
        self.assertIsNone(users.get_session_user(self.conn, session["token"]))
        with self.assertRaises(ApiError) as ctx:
            users.login(self.conn, {"username": "alice", "password": "Alice@123456"})
        self.assertApiError(ctx, 403, "ACCOUNT_DISABLED")
        enabled = users.set_user_active(
            self.conn, self.actor("admin"), self.ids["alice"], {"is_active": True}
        )
        self.assertTrue(enabled["is_active"])
        users.login(self.conn, {"username": "alice", "password": "Alice@123456"})
        with self.assertRaises(ApiError) as ctx:
            users.set_user_active(
                self.conn, self.actor("admin"), self.ids["admin"], {"is_active": False}
            )
        self.assertApiError(ctx, 409, "CANNOT_DISABLE_SELF")
        # 管理员不能禁用最后一名管理员（由另一名管理员操作时仍有一名）
        users.set_user_active(self.conn, self.actor("admin2"), self.ids["admin"], {"is_active": False})
        with self.assertRaises(ApiError) as ctx:
            users.set_user_active(
                self.conn, self.actor("admin2"), self.ids["admin2"], {"is_active": False}
            )
        self.assertEqual(ctx.exception.code, "CANNOT_DISABLE_SELF")

    def test_reset_and_change_password(self) -> None:
        old_session = users.login(self.conn, {"username": "alice", "password": "Alice@123456"})
        users.reset_password(
            self.conn, self.actor("admin"), self.ids["alice"], {"new_password": "Reset@123456"}
        )
        self.assertIsNone(users.get_session_user(self.conn, old_session["token"]))
        with self.assertRaises(ApiError):
            users.login(self.conn, {"username": "alice", "password": "Alice@123456"})
        new_session = users.login(self.conn, {"username": "alice", "password": "Reset@123456"})
        with self.assertRaises(ApiError) as ctx:
            users.change_password(
                self.conn,
                self.actor("alice"),
                {"current_password": "wrong", "new_password": "Newpass@123456"},
                new_session["token"],
            )
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        users.change_password(
            self.conn,
            self.actor("alice"),
            {"current_password": "Reset@123456", "new_password": "Newpass@123456"},
            new_session["token"],
        )
        self.assertIsNotNone(users.get_session_user(self.conn, new_session["token"]))
        users.login(self.conn, {"username": "alice", "password": "Newpass@123456"})

    def test_regular_user_only_sees_active_users_in_employee_directory(self) -> None:
        all_for_admin = users.list_users(self.conn, self.actor("admin"), include_inactive=True)
        self.assertEqual(len(all_for_admin), 7)
        active_for_alice = users.list_users(self.conn, self.actor("alice"), include_inactive=True)
        self.assertTrue(all(item["is_active"] for item in active_for_alice))
        self.assertEqual(len(active_for_alice), 6)
        filtered = users.list_users(self.conn, self.actor("alice"), department_id=2)
        self.assertEqual({item["username"] for item in filtered}, {"carol", "dave"})
        self.assertTrue(all("password_hash" not in item for item in active_for_alice))


class OrganizationAndRoomTests(ServiceTestBase):
    def test_department_management(self) -> None:
        created = organization.create_department(
            self.conn, self.actor("admin"), {"name": "行政部", "description": "行政"}
        )
        self.assertEqual(created["name"], "行政部")
        with self.assertRaises(ApiError) as ctx:
            organization.create_department(self.conn, self.actor("admin"), {"name": "行政部"})
        self.assertApiError(ctx, 409, "DUPLICATE_DEPARTMENT")
        with self.assertRaises(ApiError) as ctx:
            organization.create_department(self.conn, self.actor("alice"), {"name": "越权部门"})
        self.assertApiError(ctx, 403, "FORBIDDEN")
        updated = organization.update_department(
            self.conn, self.actor("admin"), created["id"], {"name": "综合行政部", "description": "新描述"}
        )
        self.assertEqual(updated["name"], "综合行政部")
        departments = organization.list_departments(self.conn)
        self.assertEqual(len(departments), 4)
        self.assertEqual(
            next(d for d in departments if d["id"] == 1)["employee_count"], 4
        )

    def test_room_management_and_available_query(self) -> None:
        with self.assertRaises(ApiError) as ctx:
            rooms.create_room(self.conn, self.actor("alice"), {"name": "新厅", "location": "X", "capacity": 5})
        self.assertApiError(ctx, 403, "FORBIDDEN")
        created = rooms.create_room(
            self.conn,
            self.actor("admin"),
            {"name": "新知会议室", "location": "C 座 301", "capacity": 8, "description": "小型讨论室"},
        )
        with self.assertRaises(ApiError) as ctx:
            rooms.create_room(
                self.conn, self.actor("admin"), {"name": "新知会议室", "location": "X", "capacity": 8}
            )
        self.assertEqual(ctx.exception.code, "DUPLICATE_ROOM")
        updated = rooms.update_room(
            self.conn, self.actor("admin"), created["id"], {"capacity": 12, "is_active": False}
        )
        self.assertEqual(updated["capacity"], 12)
        self.assertFalse(updated["is_active"])
        visitor_rooms = rooms.list_rooms(self.conn, self.actor("alice"), include_inactive=True)
        self.assertNotIn(created["id"], [r["id"] for r in visitor_rooms])
        admin_rooms = rooms.list_rooms(self.conn, self.actor("admin"), include_inactive=True)
        self.assertIn(created["id"], [r["id"] for r in admin_rooms])

    def test_availability_reports_conflict_and_boundary_is_free(self) -> None:
        self.make_meeting(room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        self.make_meeting(
            organizer="bob", title="另一场", room_id=2, invitees=[],
            start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11)
        )
        items = rooms.availability(
            self.conn, self.actor("alice"),
            start_time="2026-06-11T10:30", end_time="2026-06-11T11:30",
        )
        by_id = {item["id"]: item for item in items}
        self.assertFalse(by_id[1]["available"])
        self.assertEqual(by_id[1]["conflict"]["title"], "测试会议")
        self.assertFalse(by_id[2]["available"])
        self.assertNotIn(3, by_id)  # 停用会议室不出现在可用性列表
        # 首尾相接不算冲突
        items2 = rooms.availability(
            self.conn, self.actor("alice"),
            start_time="2026-06-11T11:00", end_time="2026-06-11T12:00",
        )
        self.assertTrue({item["id"]: item for item in items2}[1]["available"])
        # 排除当前编辑会议后，自身不构成冲突
        items3 = rooms.availability(
            self.conn, self.actor("alice"),
            start_time="2026-06-11T10:00", end_time="2026-06-11T11:00",
            exclude_meeting_id=1,
        )
        self.assertTrue({item["id"]: item for item in items3}[1]["available"])

    def test_room_schedule_and_soft_disable(self) -> None:
        self.make_meeting(room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        schedule = rooms.room_schedule(
            self.conn, self.actor("alice"), 1, from_date="2026-06-10", to_date="2026-06-12", now=self.NOW
        )
        self.assertEqual(len(schedule["items"]), 1)
        self.assertEqual(schedule["items"][0]["state"], "upcoming")
        with self.assertRaises(ApiError) as ctx:
            rooms.room_schedule(self.conn, self.actor("alice"), 3)
        self.assertApiError(ctx, 404, "NOT_FOUND")

    def test_room_occupancy_hides_unauthorized_meeting_details(self) -> None:
        secret = self.make_meeting(
            organizer="alice", title="机密战略会", room_id=1,
            start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11),
        )
        own = self.make_meeting(
            organizer="bob", title="公开例会", room_id=2,
            start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11),
        )
        bob_items = rooms.availability(
            self.conn, self.actor("bob"),
            start_time="2026-06-11T10:30", end_time="2026-06-11T11:30",
        )
        by_id = {item["id"]: item for item in bob_items}
        self.assertFalse(by_id[1]["available"])
        self.assertNotIn("title", by_id[1]["conflict"])
        self.assertNotIn("id", by_id[1]["conflict"])
        self.assertTrue(by_id[1]["conflict"]["restricted"])
        self.assertEqual(by_id[2]["conflict"]["title"], "公开例会")
        alice_items = rooms.availability(
            self.conn, self.actor("alice"),
            start_time="2026-06-11T10:30", end_time="2026-06-11T11:30",
        )
        self.assertEqual({item["id"]: item for item in alice_items}[1]["conflict"]["title"], "机密战略会")

        bob_schedule = rooms.room_schedule(
            self.conn, self.actor("bob"), 1,
            from_date="2026-06-10", to_date="2026-06-12", now=self.NOW,
        )
        item = bob_schedule["items"][0]
        self.assertEqual(item["id"], secret["id"])
        self.assertEqual(item["title"], "内部会议")
        self.assertEqual(item["organizer_name"], "其他员工")
        self.assertTrue(item["restricted"])
        own_schedule = rooms.room_schedule(
            self.conn, self.actor("bob"), 2,
            from_date="2026-06-10", to_date="2026-06-12", now=self.NOW,
        )
        self.assertEqual(own_schedule["items"][0]["title"], "公开例会")
        self.assertFalse(own_schedule["items"][0]["restricted"])
        self.assertEqual(own_schedule["items"][0]["id"], own["id"])
        alice_schedule = rooms.room_schedule(
            self.conn, self.actor("alice"), 1,
            from_date="2026-06-10", to_date="2026-06-12", now=self.NOW,
        )
        self.assertEqual(alice_schedule["items"][0]["title"], "机密战略会")
        admin_schedule = rooms.room_schedule(
            self.conn, self.actor("admin"), 1,
            from_date="2026-06-10", to_date="2026-06-12", now=self.NOW,
        )
        self.assertEqual(admin_schedule["items"][0]["title"], "机密战略会")

    def test_extreme_years_are_rejected_without_persisting(self) -> None:
        before = self.conn.execute("SELECT COUNT(*) FROM meetings").fetchone()[0]
        for payload in (
            {"start_time": "0001-01-01T00:00:00", "end_time": "0001-01-01T01:00:00"},
            {"start_time": "2101-01-01T00:00:00", "end_time": "2101-01-01T01:00:00"},
        ):
            with self.assertRaises(ApiError) as ctx:
                meetings.create_meeting(
                    self.conn, self.actor("alice"),
                    {"title": "极端日期", "content": "", "agenda": "",
                     "room_id": 1, "invitee_ids": [], "department_ids": [], **payload},
                )
            self.assertApiError(ctx, 422, "VALIDATION_ERROR")
        self.assertEqual(
            before, self.conn.execute("SELECT COUNT(*) FROM meetings").fetchone()[0]
        )
        for bad in ("0001-01-01", "9999-12-31"):
            with self.assertRaises(ApiError) as ctx:
                meetings.list_meetings(self.conn, self.actor("admin"), date_from=bad)
            self.assertApiError(ctx, 422, "VALIDATION_ERROR")
            with self.assertRaises(ApiError) as ctx:
                rooms.room_schedule(
                    self.conn, self.actor("admin"), 1, from_date=bad, now=self.NOW
                )
            self.assertApiError(ctx, 422, "VALIDATION_ERROR")
            with self.assertRaises(ApiError) as ctx:
                statistics.overview(self.conn, self.actor("admin"), date_to=bad)
            self.assertApiError(ctx, 422, "VALIDATION_ERROR")


class MeetingLifecycleTests(ServiceTestBase):
    def test_create_validates_and_sets_organizer_and_notifications(self) -> None:
        created = self.make_meeting(
            organizer="alice", title="产品评审",
            invitees=["bob", "carol", "bob"], departments=[2],
        )
        self.assertEqual(created["organizer_id"], self.ids["alice"])
        self.assertEqual(created["status"], "scheduled")
        self.assertEqual(created["state"], "upcoming")
        self.assertEqual(created["invitee_count"], 3)  # bob + carol + dave；重复被合并
        self.assertEqual({p["username"] for p in created["participants"]}, {"bob", "carol", "dave"})
        self.assertTrue(all(p["invitation_status"] == "pending" for p in created["participants"]))
        self.assertTrue(created["check_in_code"])
        self.assertEqual(len(created["check_in_code"]), 8)
        for username in ("bob", "carol", "dave"):
            notes = notifications.list_notifications(self.conn, self.actor(username))["items"]
            self.assertTrue(any(n["type"] == "invitation" and n["meeting_id"] == created["id"] for n in notes))
        # 停用账号 erin 不在按部门邀请的范围内
        self.assertNotIn(self.ids["erin"], {p["user_id"] for p in created["participants"]})
        with self.assertRaises(ApiError) as ctx:
            self.make_meeting(title="错误时间", start=datetime(2026, 6, 11, 12), end=datetime(2026, 6, 11, 11))
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        with self.assertRaises(ApiError) as ctx:
            self.make_meeting(
                title="邀请停用账号", invitees=["erin"],
                start=datetime(2026, 6, 12, 10), end=datetime(2026, 6, 12, 11),
            )
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        with self.assertRaises(ApiError) as ctx:
            self.make_meeting(title="停用会议室", room_id=3)
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")

    def test_duplicate_participant_is_impossible_at_database_level(self) -> None:
        created = self.make_meeting(invitees=["bob"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO meeting_participants(meeting_id, user_id) VALUES (?, ?)",
                (created["id"], self.ids["bob"]),
            )
        self.conn.execute("SAVEPOINT test_sp")
        self.conn.execute("ROLLBACK TO test_sp")
        self.conn.execute("RELEASE test_sp")

    def test_overlap_rules_including_adjacent_and_cancelled(self) -> None:
        first = self.make_meeting(
            room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11)
        )
        for start, end in [
            (datetime(2026, 6, 11, 10, 30), datetime(2026, 6, 11, 11, 30)),
            (datetime(2026, 6, 11, 10, 0), datetime(2026, 6, 11, 10, 30)),
            (datetime(2026, 6, 11, 9, 30), datetime(2026, 6, 11, 12, 0)),
        ]:
            with self.assertRaises(ApiError) as ctx:
                self.make_meeting(title="冲突会议", room_id=1, start=start, end=end)
            self.assertApiError(ctx, 409, "ROOM_CONFLICT")
        # 首尾相接：不冲突
        before = self.make_meeting(title="前一小时", room_id=1, start=datetime(2026, 6, 11, 9), end=datetime(2026, 6, 11, 10))
        after = self.make_meeting(title="后一小时", room_id=1, start=datetime(2026, 6, 11, 11), end=datetime(2026, 6, 11, 12))
        diff_room = self.make_meeting(title="另一会议室", room_id=2, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        self.assertTrue(before["id"] and after["id"] and diff_room["id"])
        # 取消后释放会议室
        meetings.cancel_meeting(self.conn, self.actor("alice"), first["id"], now=self.NOW)
        replacement = self.make_meeting(title="取消后的新预约", room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        self.assertEqual(replacement["status"], "scheduled")
        # 数据层触发器同样拒绝直接写入重叠记录
        start, end = "2026-06-11T10:15:00", "2026-06-11T10:45:00"
        with self.assertRaises(sqlite3.IntegrityError) as ctx:
            self.conn.execute(
                """INSERT INTO meetings(title,start_time,end_time,room_id,organizer_id,check_in_code)
                   VALUES ('直接写入', ?, ?, 1, ?, 'RAWCODE1')""",
                (start, end, self.ids["alice"]),
            )
        self.assertIn("ROOM_CONFLICT", str(ctx.exception))

    def test_visibility_and_list_scopes(self) -> None:
        public = self.make_meeting(title="公开关联会议", invitees=["bob"])
        private = self.make_meeting(organizer="carol", title="市场内部会议", invitees=["dave"], room_id=2)
        bob_view = meetings.list_meetings(self.conn, self.actor("bob"), page_size=50, now=self.NOW)
        self.assertEqual({item["id"] for item in bob_view["items"]}, {public["id"]})
        alice_view = meetings.list_meetings(self.conn, self.actor("alice"), page_size=50, now=self.NOW)
        self.assertEqual({item["id"] for item in alice_view["items"]}, {public["id"]})
        admin_view = meetings.list_meetings(self.conn, self.actor("admin"), page_size=50, now=self.NOW)
        self.assertEqual({item["id"] for item in admin_view["items"]}, {public["id"], private["id"]})
        organized = meetings.list_meetings(self.conn, self.actor("alice"), scope="organized", now=self.NOW)
        self.assertEqual([item["id"] for item in organized["items"]], [public["id"]])
        participated = meetings.list_meetings(self.conn, self.actor("bob"), scope="participated", now=self.NOW)
        self.assertEqual([item["id"] for item in participated["items"]], [public["id"]])
        with self.assertRaises(ApiError) as ctx:
            meetings.get_meeting_detail(self.conn, self.actor("bob"), private["id"], now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        admin_detail = meetings.get_meeting_detail(self.conn, self.actor("admin"), private["id"], now=self.NOW)
        self.assertEqual(admin_detail["title"], "市场内部会议")
        self.assertIsNotNone(admin_detail["check_in_code"])
        # 普通参会人看不到签到码
        bob_detail = meetings.get_meeting_detail(self.conn, self.actor("bob"), public["id"], now=self.NOW)
        self.assertIsNone(bob_detail["check_in_code"])
        self.assertNotIn("check_in_at", bob_detail["participants"][0])

    def test_filters_history_and_pagination(self) -> None:
        past = self.make_meeting(title="历史会议", start=datetime(2026, 6, 9, 10), end=datetime(2026, 6, 9, 11), invitees=["bob"])
        cancelled = self.make_meeting(title="已取消会议", start=datetime(2026, 6, 12, 10), end=datetime(2026, 6, 12, 11), invitees=["bob"])
        meetings.cancel_meeting(self.conn, self.actor("alice"), cancelled["id"], now=self.NOW)
        upcoming = self.make_meeting(title="未来会议", start=datetime(2026, 6, 13, 10), end=datetime(2026, 6, 13, 11), invitees=["bob"])
        history = meetings.list_meetings(self.conn, self.actor("alice"), scope="history", now=self.NOW)
        self.assertEqual({item["id"] for item in history["items"]}, {past["id"], cancelled["id"]})
        ended = meetings.list_meetings(self.conn, self.actor("alice"), state="ended", now=self.NOW)
        self.assertEqual([item["id"] for item in ended["items"]], [past["id"]])
        found = meetings.list_meetings(self.conn, self.actor("alice"), keyword="已取消", now=self.NOW)
        self.assertEqual([item["id"] for item in found["items"]], [cancelled["id"]])
        page = meetings.list_meetings(self.conn, self.actor("admin"), page=2, page_size=2, now=self.NOW)
        self.assertEqual(page["total"], 3)
        self.assertEqual(page["page"], 2)
        self.assertEqual(page["total_pages"], 2)
        self.assertEqual(len(page["items"]), 1)

    def test_modify_text_keeps_confirmations_but_time_or_room_resets(self) -> None:
        created = self.make_meeting(invitees=["bob", "carol"])
        self.respond("bob", created["id"], "accepted")
        updated = meetings.update_meeting(
            self.conn, self.actor("alice"), created["id"], {"title": "只修改标题", "agenda": "新议程"}, now=self.NOW
        )
        self.assertEqual(updated["title"], "只修改标题")
        status = {p["username"]: p["invitation_status"] for p in updated["participants"]}
        self.assertEqual(status, {"bob": "accepted", "carol": "pending"})
        before_notes = len(notifications.list_notifications(self.conn, self.actor("bob"))["items"])
        # 修改时间：所有受邀人重置为待确认，并通知重新确认
        new_start, new_end = "2026-06-11T14:00", "2026-06-11T15:00"
        changed = meetings.update_meeting(
            self.conn,
            self.actor("alice"),
            created["id"],
            {"start_time": new_start, "end_time": new_end},
            now=self.NOW,
        )
        self.assertEqual(changed["start_time"], new_start + ":00")
        self.assertTrue(all(p["invitation_status"] == "pending" for p in changed["participants"]))
        self.assertTrue(all(p["responded_at"] is None for p in changed["participants"]))
        after_notes = notifications.list_notifications(self.conn, self.actor("bob"))["items"]
        self.assertEqual(len(after_notes), before_notes + 1)
        self.assertEqual(after_notes[0]["type"], "meeting_updated")
        # 只改会议室也重置
        self.respond("bob", created["id"], "accepted")
        room_changed = meetings.update_meeting(
            self.conn, self.actor("alice"), created["id"], {"room_id": 2}, now=self.NOW
        )
        self.assertEqual(room_changed["room_id"], 2)
        self.assertTrue(all(p["invitation_status"] == "pending" for p in room_changed["participants"]))
        # 非组织者、非管理员不能修改
        with self.assertRaises(ApiError) as ctx:
            meetings.update_meeting(self.conn, self.actor("bob"), created["id"], {"title": "越权"}, now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        # 管理员可以修改任意会议
        admin_update = meetings.update_meeting(
            self.conn, self.actor("admin"), created["id"], {"title": "管理员修改"}, now=self.NOW
        )
        self.assertEqual(admin_update["title"], "管理员修改")

    def test_modify_resets_checkin_and_clears_attendance(self) -> None:
        start = self.NOW + timedelta(minutes=15)
        created = self.make_meeting(start=start, end=start + timedelta(hours=1), invitees=["bob"])
        self.respond("bob", created["id"], "accepted", now=start - timedelta(minutes=20))
        meetings.check_in(
            self.conn, self.actor("bob"), {"code": created["check_in_code"]}, now=start - timedelta(minutes=10)
        )
        detail = meetings.get_meeting_detail(self.conn, self.actor("alice"), created["id"], now=start - timedelta(minutes=5))
        self.assertEqual(detail["checked_in_count"], 1)
        changed = meetings.update_meeting(
            self.conn, self.actor("alice"), created["id"], {"end_time": to_local_str(start + timedelta(hours=2))},
            now=start - timedelta(minutes=2),
        )
        self.assertEqual(changed["checked_in_count"], 0)
        self.assertEqual(changed["participants"][0]["invitation_status"], "pending")
        # 被重置后签到记录已删除，会议尚未结束仍可重新接受
        meetings.respond_invitation(
            self.conn, self.actor("bob"), created["id"], {"status": "accepted"}, now=start - timedelta(minutes=1)
        )

    def test_update_conflict_and_cancelled_guard(self) -> None:
        one = self.make_meeting(title="会议一", room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        two = self.make_meeting(title="会议二", room_id=1, start=datetime(2026, 6, 11, 12), end=datetime(2026, 6, 11, 13))
        with self.assertRaises(ApiError) as ctx:
            meetings.update_meeting(
                self.conn, self.actor("alice"), two["id"], {"start_time": "2026-06-11T10:30", "end_time": "2026-06-11T11:30"}, now=self.NOW
            )
        self.assertApiError(ctx, 409, "ROOM_CONFLICT")
        # 自更新（时间不变）不与自己冲突
        unchanged = meetings.update_meeting(
            self.conn, self.actor("alice"), one["id"], {"title": "会议一（改名）"}, now=self.NOW
        )
        self.assertEqual(unchanged["title"], "会议一（改名）")
        meetings.cancel_meeting(self.conn, self.actor("alice"), one["id"], now=self.NOW)
        with self.assertRaises(ApiError) as ctx:
            meetings.update_meeting(self.conn, self.actor("alice"), one["id"], {"title": "不能改"}, now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")

    def test_attendee_management_dedupes_and_removes(self) -> None:
        created = self.make_meeting(invitees=["bob"])
        updated = meetings.add_participants(
            self.conn, self.actor("alice"), created["id"],
            {"user_ids": [self.ids["bob"], self.ids["carol"]], "department_ids": [2]}, now=self.NOW
        )
        self.assertEqual({p["username"] for p in updated["participants"]}, {"bob", "carol", "dave"})
        self.assertTrue(all(p["invitation_status"] == "pending" for p in updated["participants"]))
        # 已有人保持原状态
        self.respond("bob", created["id"], "accepted")
        readded = meetings.add_participants(
            self.conn, self.actor("alice"), created["id"], {"user_ids": [self.ids["bob"]]}, now=self.NOW
        )
        self.assertEqual(
            next(p for p in readded["participants"] if p["username"] == "bob")["invitation_status"], "accepted"
        )
        with self.assertRaises(ApiError) as ctx:
            meetings.add_participants(self.conn, self.actor("alice"), created["id"], {"user_ids": [self.ids["erin"]]}, now=self.NOW)
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        with self.assertRaises(ApiError) as ctx:
            meetings.add_participants(self.conn, self.actor("bob"), created["id"], {"user_ids": [self.ids["dave"]]}, now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        removed = meetings.remove_participant(self.conn, self.actor("alice"), created["id"], self.ids["carol"], now=self.NOW)
        self.assertNotIn("carol", {p["username"] for p in removed["participants"]})
        with self.assertRaises(ApiError) as ctx:
            meetings.remove_participant(self.conn, self.actor("alice"), created["id"], self.ids["carol"], now=self.NOW)
        self.assertApiError(ctx, 404, "NOT_FOUND")

    def test_cancel_retains_records_notifies_and_releases_room(self) -> None:
        created = self.make_meeting(invitees=["bob", "carol"])
        self.respond("bob", created["id"], "accepted")
        cancelled = meetings.cancel_meeting(self.conn, self.actor("alice"), created["id"], now=self.NOW)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["state"], "cancelled")
        self.assertEqual(cancelled["invitee_count"], 2)
        self.assertEqual({p["username"]: p["invitation_status"] for p in cancelled["participants"]}, {"bob": "accepted", "carol": "pending"})
        self.assertEqual(cancelled["check_in_code"], None)
        for name in ("bob", "carol"):
            latest = notifications.list_notifications(self.conn, self.actor(name))["items"][0]
            self.assertEqual(latest["type"], "meeting_cancelled")
        # 取消后时间冲突不再存在
        new = self.make_meeting(title="新会议", room_id=1, start=datetime(2026, 6, 11, 10), end=datetime(2026, 6, 11, 11))
        self.assertEqual(new["status"], "scheduled")
        with self.assertRaises(ApiError) as ctx:
            meetings.cancel_meeting(self.conn, self.actor("alice"), created["id"], now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")
        with self.assertRaises(ApiError) as ctx:
            self.respond("bob", created["id"], "declined")
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")
        with self.assertRaises(ApiError) as ctx:
            meetings.add_participants(self.conn, self.actor("alice"), created["id"], {"user_ids": [self.ids["dave"]]}, now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")

    def test_invitation_respond_rules(self) -> None:
        created = self.make_meeting(invitees=["bob"])
        result = self.respond("bob", created["id"], "accepted")
        self.assertEqual(result["my_invitation_status"], "accepted")
        self.assertIsNotNone(result["participants"][0]["responded_at"])
        declared = self.respond("bob", created["id"], "declined")
        self.assertEqual(declared["my_invitation_status"], "declined")
        self.assertFalse(declared["permissions"]["can_check_in"])
        same = self.respond("bob", created["id"], "declined")
        self.assertEqual(same["my_invitation_status"], "declined")
        with self.assertRaises(ApiError) as ctx:
            self.respond("bob", created["id"], "maybe")
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        with self.assertRaises(ApiError) as ctx:
            self.respond("carol", created["id"], "accepted")
        self.assertApiError(ctx, 403, "FORBIDDEN")
        ended = self.make_meeting(title="已结束", start=self.NOW - timedelta(hours=2), end=self.NOW - timedelta(hours=1), invitees=["bob"])
        with self.assertRaises(ApiError) as ctx:
            self.respond("bob", ended["id"], "accepted", now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_ENDED")

    def test_delete_cancelled_meeting_not_allowed_to_be_restored(self) -> None:
        created = self.make_meeting(invitees=["bob"])
        meetings.cancel_meeting(self.conn, self.actor("alice"), created["id"], now=self.NOW)
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute("UPDATE meetings SET status='scheduled', cancelled_at=NULL WHERE id=?", (created["id"],))


class CheckInTests(ServiceTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.start = self.NOW + timedelta(minutes=20)  # NOW 是 start-20 分钟，签到已开放
        self.end = self.start + timedelta(hours=1)
        self.meeting = self.make_meeting(
            title="签到测试会议", start=self.start, end=self.end,
            invitees=["bob", "carol"],
        )
        self.code = self.meeting["check_in_code"]
        self.respond("bob", self.meeting["id"], "accepted", now=self.start - timedelta(minutes=45))

    def test_check_in_success_window_and_rules(self) -> None:
        # 开始前 30 分钟尚未开放（-31 分钟）
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("bob"), {"code": self.code}, now=self.start - timedelta(minutes=31))
        self.assertApiError(ctx, 409, "CHECK_IN_NOT_OPEN")
        # 恰好开始前 30 分钟允许签到
        result = meetings.check_in(self.conn, self.actor("bob"), {"code": self.code}, now=self.start - timedelta(minutes=30))
        self.assertTrue(result["ok"])
        self.assertEqual(result["check_in_at"], utc_from_local(self.start - timedelta(minutes=30)))
        detail = meetings.get_meeting_detail(self.conn, self.actor("bob"), self.meeting["id"], now=self.start - timedelta(minutes=29))
        self.assertIsNotNone(detail["my_checked_in_at"])
        self.assertFalse(detail["permissions"]["can_check_in"])
        # 不能重复签到
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("bob"), {"code": self.code}, now=self.start)
        self.assertApiError(ctx, 409, "ALREADY_CHECKED_IN")
        # 已签到不可改回复
        with self.assertRaises(ApiError) as ctx:
            self.respond("bob", self.meeting["id"], "declined", now=self.start)
        self.assertApiError(ctx, 409, "ALREADY_CHECKED_IN")

    def test_check_in_rejects_wrong_code_pending_declined_and_not_invited(self) -> None:
        # 待确认
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("carol"), {"code": self.code}, now=self.NOW)
        self.assertApiError(ctx, 403, "NOT_ACCEPTED")
        _ = self.respond("carol", self.meeting["id"], "declined", now=self.start - timedelta(minutes=5))
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("carol"), {"code": self.code}, now=self.NOW)
        self.assertApiError(ctx, 403, "NOT_ACCEPTED")
        # 非受邀人员
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("dave"), {"code": self.code}, now=self.NOW)
        self.assertApiError(ctx, 403, "NOT_INVITED")
        # 签到码错误
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("bob"), {"code": "BADCODE1"}, now=self.NOW)
        self.assertApiError(ctx, 400, "CHECK_IN_CODE_INVALID")
        # 组织者若不在名单也不能签到
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("alice"), {"code": self.code}, now=self.NOW)
        self.assertApiError(ctx, 403, "NOT_INVITED")

    def test_check_in_closes_at_exact_end_time(self) -> None:
        # 让 carol 接受，在结束前一分钟仍可签到
        self.respond("carol", self.meeting["id"], "accepted", now=self.start)
        exact_end = self.end
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("carol"), {"code": self.code}, now=exact_end)
        self.assertApiError(ctx, 409, "CHECK_IN_CLOSED")
        ok = meetings.check_in(
            self.conn, self.actor("carol"), {"code": self.code}, now=self.end - timedelta(minutes=1)
        )
        self.assertTrue(ok["ok"])

    def test_database_trigger_requires_accepted_status(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError) as ctx:
            self.conn.execute(
                "INSERT INTO attendances(meeting_id, user_id, check_in_at) VALUES (?, ?, ?)",
                (self.meeting["id"], self.ids["carol"], utc_from_local(self.NOW)),
            )
        self.assertIn("ATTENDANCE_NOT_ALLOWED", str(ctx.exception))

    def test_cancelled_meeting_blocks_check_in(self) -> None:
        meetings.cancel_meeting(self.conn, self.actor("alice"), self.meeting["id"], now=self.NOW)
        with self.assertRaises(ApiError) as ctx:
            meetings.check_in(self.conn, self.actor("bob"), {"code": self.code}, now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")


class MinutesTests(ServiceTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.start = self.NOW - timedelta(hours=2)
        self.end = self.NOW - timedelta(hours=1)
        self.meeting = self.make_meeting(
            title="纪要及时效测试", start=self.start, end=self.end, invitees=["bob", "carol"],
            now=self.start - timedelta(days=1),
        )

    def payload(self) -> dict:
        return {
            "content": "会议主要内容",
            "discussion": "讨论事项一\n讨论事项二",
            "conclusions": "达成一致结论",
            "action_items": [
                {"content": "完成需求文档", "owner_id": self.ids["bob"]},
                {"content": "跟进测试", "owner_id": self.ids["carol"]},
            ],
        }

    def test_minutes_can_only_be_created_after_end_by_organizer(self) -> None:
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], self.payload(), now=self.end - timedelta(minutes=1))
        self.assertApiError(ctx, 409, "MEETING_NOT_ENDED")
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("admin"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("bob"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        saved = minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertEqual(saved["content"], "会议主要内容")
        self.assertEqual(len(saved["action_items"]), 2)
        self.assertEqual(saved["action_items"][0]["owner_name"], "鲍勃")

    def test_participants_can_view_minutes_but_not_edit_and_others_cannot(self) -> None:
        minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], self.payload(), now=self.NOW)
        viewed = minutes.get_minutes(self.conn, self.actor("bob"), self.meeting["id"])
        self.assertEqual(viewed["conclusions"], "达成一致结论")
        # 管理员可查看但不可代改
        self.assertEqual(minutes.get_minutes(self.conn, self.actor("admin"), self.meeting["id"])["content"], "会议主要内容")
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("admin"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        # 未受邀员工不可查看
        with self.assertRaises(ApiError) as ctx:
            minutes.get_minutes(self.conn, self.actor("dave"), self.meeting["id"])
        self.assertApiError(ctx, 403, "FORBIDDEN")
        # 参会人不能修改
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("bob"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")

    def test_update_minutes_replaces_action_items_transactionally(self) -> None:
        minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], self.payload(), now=self.NOW)
        changed = self.payload()
        changed["conclusions"] = "更新后的结论"
        changed["action_items"] = [{"content": "唯一待办", "owner_id": self.ids["dave"]}]
        updated = minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], changed, now=self.NOW + timedelta(minutes=10))
        self.assertEqual(updated["conclusions"], "更新后的结论")
        self.assertEqual(len(updated["action_items"]), 1)
        self.assertEqual(updated["action_items"][0]["content"], "唯一待办")
        # 无效责任人导致整个更新回滚
        bad = self.payload()
        bad["content"] = "不应写入"
        bad["action_items"] = [{"content": "无效", "owner_id": 99999}]
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], bad, now=self.NOW)
        self.assertEqual(ctx.exception.code, "VALIDATION_ERROR")
        persisted = minutes.get_minutes(self.conn, self.actor("alice"), self.meeting["id"])
        self.assertEqual(persisted["content"], "会议主要内容")
        self.assertEqual(len(persisted["action_items"]), 1)

    def test_cancelled_or_not_ended_meeting_guards_and_hidden_minutes(self) -> None:
        with self.assertRaises(ApiError) as ctx:
            minutes.get_minutes(self.conn, self.actor("bob"), self.meeting["id"])
        self.assertApiError(ctx, 404, "NOT_FOUND")
        meetings.cancel_meeting(self.conn, self.actor("alice"), self.meeting["id"], now=self.NOW)
        with self.assertRaises(ApiError) as ctx:
            minutes.save_minutes(self.conn, self.actor("alice"), self.meeting["id"], self.payload(), now=self.NOW)
        self.assertApiError(ctx, 409, "MEETING_CANCELLED")


class StatisticsAndNotificationTests(ServiceTestBase):
    def test_admin_global_statistics_and_period_filter(self) -> None:
        # 两场已结束、一场未来、一场取消；含接受/拒绝/待确认与签到情况
        a = self.make_meeting(title="历史 A", start=self.NOW - timedelta(days=3), end=self.NOW - timedelta(days=3) + timedelta(hours=1), invitees=["bob", "carol"], now=self.NOW - timedelta(days=5))
        self.respond("bob", a["id"], "accepted", now=self.NOW - timedelta(days=4))
        self.respond("carol", a["id"], "declined", now=self.NOW - timedelta(days=4))
        meetings.check_in(self.conn, self.actor("bob"), {"code": a["check_in_code"]}, now=self.NOW - timedelta(days=3) + timedelta(minutes=5))
        b = self.make_meeting(title="未来 B", start=self.NOW + timedelta(days=1), end=self.NOW + timedelta(days=1, hours=1), invitees=["bob", "carol"], room_id=2, now=self.NOW - timedelta(days=1))
        self.respond("bob", b["id"], "accepted", now=self.NOW)
        c = self.make_meeting(title="取消 C", start=self.NOW + timedelta(days=2), end=self.NOW + timedelta(days=2, hours=1), invitees=["bob"], now=self.NOW - timedelta(days=1))
        meetings.cancel_meeting(self.conn, self.actor("alice"), c["id"], now=self.NOW)
        with self.assertRaises(ApiError) as ctx:
            statistics.overview(self.conn, self.actor("alice"), now=self.NOW)
        self.assertApiError(ctx, 403, "FORBIDDEN")
        stats = statistics.overview(self.conn, self.actor("admin"), now=self.NOW)
        self.assertEqual(stats["summary"]["total_meetings"], 3)
        self.assertEqual(stats["summary"]["ended"], 1)
        self.assertEqual(stats["summary"]["upcoming"], 1)
        self.assertEqual(stats["summary"]["cancelled"], 1)
        # 邀请统计仅包含有效会议
        self.assertEqual(stats["invitation"], {"pending": 1, "accepted": 2, "declined": 1, "total": 4, "response_rate": 75.0, "acceptance_rate": 50.0})
        # 到会率只统计已开始的有效会议
        self.assertEqual(stats["checkin"], {"expected": 1, "checked_in": 1, "not_checked_in": 0, "rate": 100.0})
        depts = {d["department_name"]: d for d in stats["department_stats"]}
        self.assertEqual(depts["产品研发部"]["meeting_count"], 2)
        self.assertEqual(depts["产品研发部"]["cancelled_count"], 1)
        room_stats = {r["room_name"]: r for r in stats["room_stats"]}
        self.assertEqual(room_stats["星海会议室"]["meeting_count"], 1)
        self.assertEqual(room_stats["星海会议室"]["booked_minutes"], 60)
        self.assertEqual(room_stats["远航会议室"]["meeting_count"], 1)
        # 按日期过滤，只统计未来会议 B 所在的日期
        only_b = statistics.overview(
            self.conn, self.actor("admin"),
            date_from=(self.NOW + timedelta(days=1)).strftime("%Y-%m-%d"),
            date_to=(self.NOW + timedelta(days=1)).strftime("%Y-%m-%d"),
            now=self.NOW,
        )
        self.assertEqual(only_b["summary"]["total_meetings"], 1)
        self.assertEqual(only_b["invitation"]["total"], 2)
        self.assertEqual(only_b["checkin"]["expected"], 0)

    def test_seed_dataset_supports_dashboard_and_statistics(self) -> None:
        # 使用独立的临时库验证演示数据与统计视图
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seed.db"
            init_database(path, seed=False)
            conn = connect(path)
            try:
                fixed_now = datetime(2026, 9, 16, 10, 15)
                seed_database(conn, fixed_now)
                admin = dict(conn.execute("SELECT u.*, d.name AS department_name FROM users u LEFT JOIN departments d ON d.id=u.department_id WHERE username='admin'").fetchone())
                zhang = dict(conn.execute("SELECT u.*, d.name AS department_name FROM users u LEFT JOIN departments d ON d.id=u.department_id WHERE username='zhangwei'").fetchone())
                dash = statistics.dashboard(conn, zhang, now=fixed_now)
                self.assertEqual(dash["role"], "employee")
                self.assertGreaterEqual(dash["summary"]["pending_invitation_count"], 1)
                self.assertTrue(any(item["can_check_in"] for item in dash["next_meetings"]))
                stats = statistics.overview(conn, admin, now=fixed_now)
                self.assertEqual(stats["summary"]["total_meetings"], 11)
                self.assertEqual(stats["summary"]["cancelled"], 1)
                self.assertGreater(stats["checkin"]["checked_in"], 0)
                self.assertEqual(len(stats["department_stats"]), 5)
                self.assertEqual(len(stats["room_stats"]), 4)
            finally:
                conn.close()

    def test_notification_read_state_and_ownership(self) -> None:
        created = self.make_meeting(invitees=["bob", "carol"])
        bob_notes = notifications.list_notifications(self.conn, self.actor("bob"))
        self.assertGreaterEqual(bob_notes["unread_count"], 1)
        note_id = bob_notes["items"][0]["id"]
        with self.assertRaises(ApiError) as ctx:
            notifications.mark_read(self.conn, self.actor("carol"), note_id)
        self.assertApiError(ctx, 404, "NOT_FOUND")
        result = notifications.mark_read(self.conn, self.actor("bob"), note_id)
        self.assertTrue(result["ok"])
        after = notifications.list_notifications(self.conn, self.actor("bob"))
        self.assertEqual(after["unread_count"], bob_notes["unread_count"] - 1)
        notifications.mark_all_read(self.conn, self.actor("bob"))
        self.assertEqual(notifications.unread_count(self.conn, self.ids["bob"]), 0)
        # 不影响其他人的未读
        self.assertEqual(notifications.unread_count(self.conn, self.ids["carol"]), 1)


if __name__ == "__main__":
    unittest.main()
