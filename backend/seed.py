"""演示数据初始化。

演示会议围绕数据库初始化时刻动态生成：包含一场正在进行（可签到）的会议、
一场即将开始的会议、多场未来会议、已结束并有纪要的会议以及一场已取消会议。
这样首次启动系统即可完整体验全部业务流程。
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, time, timedelta
from typing import Any

from . import security
from .db import transaction
from .services import meetings as meeting_service
from .services import minutes as minutes_service
from .timeutil import now_local, to_local_str, utc_from_local

ADMIN_PASSWORD = "Admin@123456"
EMPLOYEE_PASSWORD = "Emp@123456"

DEPARTMENTS = [
    (1, "产品研发部", "负责产品规划、研发与交付，持续打磨企业级产品体验。"),
    (2, "市场运营部", "负责市场拓展、品牌运营与客户增长。"),
    (3, "人力资源部", "负责人才招聘、员工发展与组织文化建设。"),
    (4, "财务部", "负责预算管理、财务核算与经营分析。"),
    (5, "行政管理部", "负责行政事务、办公环境与会议资源管理。"),
]

# username, employee_no, name, role, department_id, title, is_active
USERS = [
    ("admin", "A0001", "系统管理员", "admin", 5, "系统管理员", 1),
    ("zhangwei", "A0002", "张伟", "employee", 1, "后端工程师", 1),
    ("lina", "A0003", "李娜", "employee", 1, "产品经理", 1),
    ("sunyue", "A0004", "孙悦", "employee", 1, "前端工程师", 1),
    ("wugang", "A0005", "吴刚", "employee", 1, "测试工程师", 1),
    ("wangfang", "A0006", "王芳", "employee", 2, "市场经理", 1),
    ("liuyang", "A0007", "刘洋", "employee", 2, "运营专员", 1),
    ("hejun", "A0008", "何俊", "employee", 2, "渠道专员", 0),
    ("chenjing", "A0009", "陈静", "employee", 3, "HRBP", 1),
    ("zhaolei", "A0010", "赵磊", "employee", 4, "财务分析师", 1),
    ("zhoumin", "A0011", "周敏", "employee", 5, "行政专员", 1),
]

ROOMS = [
    ("星海会议室", "A 座 5 层 · 501", 12, "适合产品评审与研发例会，配备 75 英寸智能会议屏与视频会议终端。"),
    ("远航会议室", "A 座 6 层 · 608", 20, "中型研讨会议室，支持分组讨论与无线投屏。"),
    ("领航报告厅", "B 座 2 层 · 多功能厅", 60, "大型培训与全员会议场地，配备舞台、扩声系统及阶梯座席。"),
    ("栖木洽谈室", "A 座 5 层 · 508", 6, "小型洽谈与面试空间，环境安静，适合快速沟通。"),
]


def _utc(local_dt: datetime) -> str:
    return utc_from_local(local_dt)


def _part(conn: sqlite3.Connection, meeting_id: int, username: str, actor: dict[str, Any], answer: str, at: datetime) -> None:
    users = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if users is None:
        raise RuntimeError(f"seed user not found: {username}")
    person = {"id": users["id"], "name": username, "role": "employee"}
    meeting_service.respond_invitation(conn, person, meeting_id, {"status": answer}, now=at)
    conn.execute(
        """UPDATE notifications SET read_at = ?
           WHERE user_id = ? AND meeting_id = ? AND type = 'invitation' AND read_at IS NULL""",
        (_utc(at), users["id"], meeting_id),
    )


def _sign_in(conn: sqlite3.Connection, meeting_id: int, username: str, at: datetime) -> None:
    user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    code = conn.execute(
        "SELECT check_in_code FROM meetings WHERE id = ?", (meeting_id,)
    ).fetchone()["check_in_code"]
    meeting_service.check_in(conn, dict(user), {"code": code}, now=at)


def seed_database(conn: sqlite3.Connection, now: datetime | None = None) -> None:
    anchor = (now or now_local()).replace(second=0, microsecond=0)
    today = anchor.date()

    def day_at(offset: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(today + timedelta(days=offset), time(hour, minute))

    with transaction(conn, immediate=True):
        for dept_id, name, description in DEPARTMENTS:
            conn.execute(
                "INSERT INTO departments(id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (dept_id, name, description, _utc(anchor - timedelta(days=60)), _utc(anchor - timedelta(days=60))),
            )
        for index, (username, employee_no, name, role, dept_id, title, active) in enumerate(USERS, start=1):
            password = ADMIN_PASSWORD if role == "admin" else EMPLOYEE_PASSWORD
            conn.execute(
                """INSERT INTO users
                   (username, employee_no, name, password_hash, role, department_id,
                    title, email, phone, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    username,
                    employee_no,
                    name,
                    security.hash_password(password),
                    role,
                    dept_id,
                    title,
                    f"{username}@huixu.example",
                    f"1380000{index:04d}",
                    active,
                    _utc(anchor - timedelta(days=50)),
                    _utc(anchor - timedelta(days=50)),
                ),
            )
        for name, location, capacity, description in ROOMS:
            conn.execute(
                "INSERT INTO rooms(name, location, capacity, description, is_active, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
                (name, location, capacity, description, _utc(anchor - timedelta(days=50)), _utc(anchor - timedelta(days=50))),
            )

    def actor(username: str) -> dict[str, Any]:
        row = conn.execute(
            """SELECT u.id, u.username, u.name, u.role, u.department_id, u.is_active
               FROM users u WHERE u.username = ?""",
            (username,),
        ).fetchone()
        if row is None:
            raise RuntimeError(f"seed actor not found: {username}")
        return dict(row)

    def create(
        organizer: str,
        title: str,
        start: datetime,
        end: datetime,
        room_id: int,
        invitees: list[str],
        *,
        content: str,
        agenda: str,
        created_at: datetime,
    ) -> int:
        user_ids = []
        for username in invitees:
            row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if row is None:
                raise RuntimeError(f"seed invitee not found: {username}")
            user_ids.append(int(row["id"]))
        result = meeting_service.create_meeting(
            conn,
            actor(organizer),
            {
                "title": title,
                "content": content,
                "agenda": agenda,
                "start_time": to_local_str(start),
                "end_time": to_local_str(end),
                "room_id": room_id,
                "invitee_ids": user_ids,
            },
            now=created_at,
        )
        return int(result["id"])

    # ------------------------------------------------------------
    # M1 正在进行（签到窗口已开放，张伟已接受邀请、可直接签到）
    # ------------------------------------------------------------
    m0_start, m0_end = anchor - timedelta(minutes=20), anchor + timedelta(minutes=40)
    m0 = create(
        "wangfang",
        "第四季度项目复盘会",
        m0_start,
        m0_end,
        2,
        ["zhangwei", "lina", "sunyue", "liuyang", "chenjing"],
        content="复盘第四季度重点项目交付情况，梳理里程碑达成、风险与经验教训，并明确下一阶段的改进动作。",
        agenda="1. 各项目里程碑完成情况回顾\n2. 关键风险与阻塞问题复盘\n3. 跨团队协作改进建议\n4. 下阶段重点与行动项确认",
        created_at=anchor - timedelta(hours=5),
    )
    _part(conn, m0, "zhangwei", actor("wangfang"), "accepted", anchor - timedelta(hours=2))
    _part(conn, m0, "lina", actor("wangfang"), "accepted", anchor - timedelta(hours=3))
    _part(conn, m0, "sunyue", actor("wangfang"), "accepted", anchor - timedelta(hours=3))
    _part(conn, m0, "liuyang", actor("wangfang"), "accepted", anchor - timedelta(hours=2))
    _part(conn, m0, "chenjing", actor("wangfang"), "declined", anchor - timedelta(hours=4))
    _sign_in(conn, m0, "sunyue", anchor - timedelta(minutes=15))
    _sign_in(conn, m0, "liuyang", anchor - timedelta(minutes=10))

    # ------------------------------------------------------------
    # M2 即将开始（产品研发周会，签到也即将开放）
    # ------------------------------------------------------------
    m1_start, m1_end = anchor + timedelta(minutes=15), anchor + timedelta(minutes=75)
    m1 = create(
        "lina",
        "产品研发周会 · 迭代评审",
        m1_start,
        m1_end,
        1,
        ["zhangwei", "sunyue", "wugang"],
        content="评审当前迭代的需求完成情况、缺陷修复进展与发布准备度，确认下周迭代计划。",
        agenda="1. 本周迭代目标达成情况\n2. 核心需求与缺陷演示\n3. 发布风险与依赖确认\n4. 下周迭代计划",
        created_at=anchor - timedelta(hours=1),
    )
    _part(conn, m1, "zhangwei", actor("lina"), "accepted", anchor - timedelta(minutes=30))
    _part(conn, m1, "sunyue", actor("lina"), "accepted", anchor - timedelta(minutes=25))

    # ------------------------------------------------------------
    # M3 年度预算沟通会（多部门、含待确认邀请）
    # ------------------------------------------------------------
    m2_start, m2_end = day_at(3, 14), day_at(3, 16)
    m2 = create(
        "zhaolei",
        "2027 年度预算沟通会",
        m2_start,
        m2_end,
        3,
        ["admin", "zhangwei", "wangfang", "lina", "chenjing"],
        content="对齐 2027 年度各部门预算编制口径、关键投入方向与审批节点，解答预算填报中的常见问题。",
        agenda="1. 2027 年预算编制总体要求\n2. 各部门投入重点与预算盘子\n3. 预算模板与填报口径说明\n4. 时间节点与答疑",
        created_at=anchor - timedelta(hours=3),
    )
    _part(conn, m2, "admin", actor("zhaolei"), "accepted", anchor - timedelta(hours=2))
    _part(conn, m2, "lina", actor("zhaolei"), "accepted", anchor - timedelta(hours=2))

    # ------------------------------------------------------------
    # M4 新员工入职培训沟通会
    # ------------------------------------------------------------
    m3_start, m3_end = day_at(5, 9, 30), day_at(5, 11)
    m3 = create(
        "chenjing",
        "新员工入职培训沟通会",
        m3_start,
        m3_end,
        2,
        ["zhoumin", "zhangwei", "sunyue"],
        content="介绍新员工入职培训安排、导师带教机制与试用期评估要求，听取各部门对培训内容的建议。",
        agenda="1. 入职培训课程安排\n2. 导师带教与试用期评估\n3. 各部门建议收集\n4. 下一步安排",
        created_at=anchor - timedelta(hours=3),
    )
    _part(conn, m3, "zhoumin", actor("chenjing"), "accepted", anchor - timedelta(hours=2))
    _part(conn, m3, "zhangwei", actor("chenjing"), "accepted", anchor - timedelta(hours=1))

    # ------------------------------------------------------------
    # M5 张伟组织的未来会议
    # ------------------------------------------------------------
    m4_start, m4_end = day_at(2, 15), day_at(2, 16)
    m4 = create(
        "zhangwei",
        "客户端性能优化专题会",
        m4_start,
        m4_end,
        1,
        ["sunyue", "lina", "wugang"],
        content="分析客户端启动耗时与高频页面卡顿问题，讨论渲染、缓存与接口聚合的优化方案。",
        agenda="1. 性能基线数据回顾\n2. 启动耗时专项分析\n3. 高频页面渲染优化\n4. 优化任务拆分",
        created_at=anchor - timedelta(hours=2),
    )
    _part(conn, m4, "sunyue", actor("zhangwei"), "accepted", anchor - timedelta(hours=1, minutes=30))
    _part(conn, m4, "wugang", actor("zhangwei"), "accepted", anchor - timedelta(hours=1))

    # ------------------------------------------------------------
    # M6 已取消会议（仍保留参会记录，但不占用会议室）
    # ------------------------------------------------------------
    m5_start, m5_end = day_at(1, 14), day_at(1, 15)
    m5 = create(
        "zhoumin",
        "年度团建筹备会",
        m5_start,
        m5_end,
        2,
        ["zhangwei", "wangfang", "liuyang", "chenjing"],
        content="讨论年度团建活动方案、预算分配与各部门联络人安排。",
        agenda="1. 团建方案备选\n2. 预算与人数统计\n3. 各部门联络人\n4. 筹备时间表",
        created_at=anchor - timedelta(days=2),
    )
    _part(conn, m5, "wangfang", actor("zhoumin"), "accepted", anchor - timedelta(days=1, hours=3))
    _part(conn, m5, "liuyang", actor("zhoumin"), "accepted", anchor - timedelta(days=1, hours=2))
    _part(conn, m5, "chenjing", actor("zhoumin"), "declined", anchor - timedelta(days=1, hours=4))
    meeting_service.cancel_meeting(conn, actor("zhoumin"), m5, now=anchor - timedelta(days=1))

    # ------------------------------------------------------------
    # M7 历史培训：有纪要、多条待办
    # ------------------------------------------------------------
    m6_start, m6_end = day_at(-7, 14), day_at(-7, 15, 30)
    m6 = create(
        "chenjing",
        "数据安全与合规专题培训",
        m6_start,
        m6_end,
        3,
        ["admin", "zhangwei", "sunyue", "lina", "wangfang", "liuyang"],
        content="围绕数据分级分类、个人信息保护、权限审批与安全事件报告流程开展专题培训。",
        agenda="1. 数据安全法规要点\n2. 公司数据分级分类制度\n3. 典型场景与红线案例\n4. 权限自查与答疑",
        created_at=m6_start - timedelta(days=3),
    )
    for name in ("admin", "zhangwei", "sunyue", "lina", "wangfang"):
        _part(conn, m6, name, actor("chenjing"), "accepted", m6_start - timedelta(days=1))
    _part(conn, m6, "liuyang", actor("chenjing"), "declined", m6_start - timedelta(days=1, hours=2))
    for index, name in enumerate(("admin", "zhangwei", "sunyue", "lina", "wangfang")):
        _sign_in(conn, m6, name, m6_start - timedelta(minutes=15 - index))
    minutes_service.save_minutes(
        conn,
        actor("chenjing"),
        m6,
        {
            "content": "本次培训围绕《数据安全法》《个人信息保护法》及公司数据分级分类制度展开，结合研发、市场与职能岗位的典型场景，讲解数据全生命周期中的安全要求和合规红线。",
            "discussion": "1. 研发环境中的测试数据脱敏方案；\n2. 客户信息的收集、存储与对外提供边界；\n3. 外包及协作方访问权限的审批与回收；\n4. 数据安全事件的报告流程。",
            "conclusions": "1. 测试环境禁止使用未脱敏的生产数据；\n2. 涉及客户信息的导出须经部门负责人和数据管理员双重审批；\n3. 各部门在月底前完成一次权限自查。",
            "action_items": [
                {"content": "完成本部门数据资产清单梳理", "owner_id": actor("zhangwei")["id"]},
                {"content": "更新权限审批流程并发布操作指引", "owner_id": actor("chenjing")["id"]},
                {"content": "组织全员完成数据安全在线测验", "owner_id": actor("zhoumin")["id"]},
            ],
        },
        now=m6_end + timedelta(hours=1),
    )

    # ------------------------------------------------------------
    # M8 张伟组织的历史会议：有纪要
    # ------------------------------------------------------------
    m7_start, m7_end = day_at(-3, 10), day_at(-3, 11)
    m7 = create(
        "zhangwei",
        "产品体验复盘会",
        m7_start,
        m7_end,
        1,
        ["lina", "sunyue", "wangfang", "chenjing"],
        content="复盘近期产品体验走查结果与用户反馈，聚焦新用户引导、列表筛选效率与移动端适配问题。",
        agenda="1. 用户反馈概览\n2. 新用户引导体验走查\n3. 移动端适配问题\n4. 改进项与优先级",
        created_at=m7_start - timedelta(days=2),
    )
    _part(conn, m7, "lina", actor("zhangwei"), "accepted", m7_start - timedelta(days=1))
    _part(conn, m7, "sunyue", actor("zhangwei"), "accepted", m7_start - timedelta(days=1))
    _part(conn, m7, "wangfang", actor("zhangwei"), "accepted", m7_start - timedelta(days=1, hours=1))
    _part(conn, m7, "chenjing", actor("zhangwei"), "declined", m7_start - timedelta(days=1, hours=2))
    for name in ("lina", "sunyue"):
        _sign_in(conn, m7, name, m7_start - timedelta(minutes=8))
    minutes_service.save_minutes(
        conn,
        actor("zhangwei"),
        m7,
        {
            "content": "会议复盘了近期产品体验走查结果与用户反馈，聚焦新用户引导、列表筛选效率与移动端适配三个问题。",
            "discussion": "1. 新用户首次创建会议的路径较长；\n2. 会议列表筛选条件不够直观；\n3. 移动端日历视图存在样式错位；\n4. 用户反馈渠道分散，闭环周期偏长。",
            "conclusions": "1. 将新用户引导优化列为下个迭代 P1 需求；\n2. 统一移动端与桌面端的状态标签规范；\n3. 建立每周一次的用户反馈评审机制。",
            "action_items": [
                {"content": "整理高频反馈 Top 10 并更新需求池", "owner_id": actor("lina")["id"]},
                {"content": "优化新用户引导流程的交互稿", "owner_id": actor("sunyue")["id"]},
            ],
        },
        now=m7_end + timedelta(hours=1),
    )

    # ------------------------------------------------------------
    # M9 研发效能工作坊：李娜组织、有纪要
    # ------------------------------------------------------------
    m8_start, m8_end = day_at(-5, 9, 30), day_at(-5, 11, 30)
    m8 = create(
        "lina",
        "研发效能提升工作坊",
        m8_start,
        m8_end,
        2,
        ["admin", "zhangwei", "sunyue", "wugang"],
        content="围绕需求交付周期、代码评审效率与自动化测试覆盖情况开展研讨，识别研发流程中的主要等待环节。",
        agenda="1. 交付周期数据拆解\n2. 代码评审效率讨论\n3. 自动化测试覆盖现状\n4. 改进举措与负责人",
        created_at=m8_start - timedelta(days=2),
    )
    for name in ("zhangwei", "sunyue", "wugang"):
        _part(conn, m8, name, actor("lina"), "accepted", m8_start - timedelta(days=1))
    _part(conn, m8, "admin", actor("lina"), "declined", m8_start - timedelta(days=1, hours=2))
    for name in ("zhangwei", "sunyue", "wugang"):
        _sign_in(conn, m8, name, m8_start - timedelta(minutes=6))
    minutes_service.save_minutes(
        conn,
        actor("lina"),
        m8,
        {
            "content": "围绕需求交付周期、代码评审效率与自动化测试覆盖情况开展研讨，识别研发流程中的主要等待环节。",
            "discussion": "1. 需求进入开发前的验收标准不清晰；\n2. 代码评审平均等待时间偏长；\n3. 回归测试仍依赖人工执行；\n4. 构建失败通知分散在多个渠道。",
            "conclusions": "1. 需求评审时同步输出可验证的验收标准；\n2. 约定 4 小时内完成首次代码评审响应；\n3. 优先为核心链路补齐自动化回归用例。",
            "action_items": [
                {"content": "完善 CI 流水线并接入代码质量门禁", "owner_id": actor("zhangwei")["id"]},
                {"content": "整理自动化测试用例补充清单", "owner_id": actor("wugang")["id"]},
            ],
        },
        now=m8_end + timedelta(hours=1),
    )

    # ------------------------------------------------------------
    # M10 尚未补纪要的历史会议
    # ------------------------------------------------------------
    m9_start, m9_end = day_at(-10, 15), day_at(-10, 16, 30)
    m9 = create(
        "wangfang",
        "渠道合作月度沟通会",
        m9_start,
        m9_end,
        2,
        ["admin", "liuyang", "zhaolei"],
        content="回顾本月渠道合作进展，对齐重点伙伴的联合活动排期、线索转化数据与费用结算安排。",
        agenda="1. 本月渠道数据回顾\n2. 重点伙伴项目进展\n3. 联合活动排期\n4. 费用与结算",
        created_at=m9_start - timedelta(days=2),
    )
    _part(conn, m9, "admin", actor("wangfang"), "accepted", m9_start - timedelta(days=1))
    _part(conn, m9, "liuyang", actor("wangfang"), "accepted", m9_start - timedelta(days=1))
    _part(conn, m9, "zhaolei", actor("wangfang"), "accepted", m9_start - timedelta(days=1))
    _sign_in(conn, m9, "liuyang", m9_start - timedelta(minutes=7))
    _sign_in(conn, m9, "zhaolei", m9_start - timedelta(minutes=4))

    # ------------------------------------------------------------
    # M11 研发中心月度技术分享（张伟组织）
    # ------------------------------------------------------------
    m10_start, m10_end = day_at(-14, 16), day_at(-14, 17, 30)
    m10 = create(
        "zhangwei",
        "研发中心月度技术分享",
        m10_start,
        m10_end,
        3,
        ["admin", "lina", "sunyue", "wugang"],
        content="分享本月的技术实践与工程案例，促进跨团队经验交流与知识沉淀。",
        agenda="1. 本月技术主题分享\n2. 工程实践案例讨论\n3. 下月分享主题征集",
        created_at=m10_start - timedelta(days=2),
    )
    for name in ("lina", "sunyue", "wugang"):
        _part(conn, m10, name, actor("zhangwei"), "accepted", m10_start - timedelta(days=1))
    _part(conn, m10, "admin", actor("zhangwei"), "declined", m10_start - timedelta(days=1, hours=2))
    for name in ("lina", "sunyue", "wugang"):
        _sign_in(conn, m10, name, m10_start - timedelta(minutes=5))


if __name__ == "__main__":
    from .config import database_path
    from .db import init_database

    path = init_database(seed=True, reset=True)
    print(f"数据库已初始化：{path}")
