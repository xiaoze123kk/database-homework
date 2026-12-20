-- ============================================================
-- 会序 · 企业内部会议管理系统
-- SQLite 数据库模式（DDL）
-- 时间约定：
--   * 会议开始/结束时间：企业本地时间（Asia/Shanghai），格式 YYYY-MM-DDTHH:MM:SS
--   * 审计、邀请回复、签到、通知等实际发生时间：UTC，格式 YYYY-MM-DDTHH:MM:SSZ
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- 1. 部门
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS departments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL COLLATE NOCASE UNIQUE
                CHECK (length(trim(name)) BETWEEN 1 AND 50),
    description TEXT    NOT NULL DEFAULT ''
                CHECK (length(description) <= 500),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- ------------------------------------------------------------
-- 2. 用户（系统管理员 / 普通员工）
--    普通员工必须归属且仅归属一个部门；账号只能由管理员创建。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL COLLATE NOCASE UNIQUE
                  CHECK (length(trim(username)) BETWEEN 2 AND 32),
    employee_no   TEXT    NOT NULL COLLATE NOCASE UNIQUE
                  CHECK (length(trim(employee_no)) BETWEEN 2 AND 32),
    name          TEXT    NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 50),
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'employee'
                  CHECK (role IN ('admin', 'employee')),
    department_id INTEGER REFERENCES departments(id) ON DELETE RESTRICT,
    title         TEXT    NOT NULL DEFAULT '' CHECK (length(title) <= 60),
    email         TEXT    NOT NULL DEFAULT '' CHECK (length(email) <= 100),
    phone         TEXT    NOT NULL DEFAULT '' CHECK (length(phone) <= 30),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    last_login_at TEXT,
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (role = 'admin' OR department_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_users_department ON users(department_id, is_active);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role, is_active);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique
    ON users(lower(email)) WHERE email <> '';

-- ------------------------------------------------------------
-- 3. 会议室
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rooms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL COLLATE NOCASE UNIQUE
                CHECK (length(trim(name)) BETWEEN 1 AND 60),
    location    TEXT    NOT NULL CHECK (length(trim(location)) BETWEEN 1 AND 120),
    capacity    INTEGER NOT NULL CHECK (capacity BETWEEN 1 AND 10000),
    description TEXT    NOT NULL DEFAULT '' CHECK (length(description) <= 500),
    is_active   INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_rooms_active ON rooms(is_active);

-- ------------------------------------------------------------
-- 4. 会议
--    status 仅存储 scheduled（有效）/ cancelled（已取消）；
--    未开始 / 进行中 / 已结束 由服务端根据当前时间实时派生。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS meetings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 120),
    content       TEXT    NOT NULL DEFAULT '' CHECK (length(content) <= 10000),
    start_time    TEXT    NOT NULL CHECK (
                    start_time GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
                  ),
    end_time      TEXT    NOT NULL CHECK (
                    end_time GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
                  ),
    room_id       INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
    organizer_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    agenda        TEXT    NOT NULL DEFAULT '' CHECK (length(agenda) <= 10000),
    status        TEXT    NOT NULL DEFAULT 'scheduled'
                  CHECK (status IN ('scheduled', 'cancelled')),
    check_in_code TEXT    NOT NULL UNIQUE
                  CHECK (length(check_in_code) >= 6),
    cancelled_at  TEXT,
    cancelled_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK (end_time > start_time),
    CHECK (substr(start_time, 1, 4) BETWEEN '2000' AND '2100'),
    CHECK (substr(end_time, 1, 4) BETWEEN '2000' AND '2100'),
    CHECK (
        (status = 'scheduled' AND cancelled_at IS NULL)
        OR (status = 'cancelled' AND cancelled_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_meetings_room_time
    ON meetings(room_id, status, start_time, end_time);
CREATE INDEX IF NOT EXISTS idx_meetings_organizer_time
    ON meetings(organizer_id, start_time);
CREATE INDEX IF NOT EXISTS idx_meetings_status_time
    ON meetings(status, start_time);

-- 同一会议室的有效会议不允许时间重叠。
-- 判定条件：existing.start < new.end AND existing.end > new.start。
-- 因此首尾相接（existing.end = new.start 或 new.end = existing.start）不算冲突。
-- 已取消的会议 status = 'cancelled'，不参与冲突判定。
CREATE TRIGGER IF NOT EXISTS trg_meetings_no_overlap_insert
BEFORE INSERT ON meetings
WHEN NEW.status = 'scheduled'
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1
            FROM meetings m
            WHERE m.room_id = NEW.room_id
              AND m.status = 'scheduled'
              AND m.start_time < NEW.end_time
              AND m.end_time > NEW.start_time
        )
        THEN RAISE(ABORT, 'ROOM_CONFLICT')
    END;
END;

CREATE TRIGGER IF NOT EXISTS trg_meetings_no_overlap_update
BEFORE UPDATE OF room_id, start_time, end_time, status ON meetings
WHEN NEW.status = 'scheduled'
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1
            FROM meetings m
            WHERE m.room_id = NEW.room_id
              AND m.status = 'scheduled'
              AND m.id <> NEW.id
              AND m.start_time < NEW.end_time
              AND m.end_time > NEW.start_time
        )
        THEN RAISE(ABORT, 'ROOM_CONFLICT')
    END;
END;

-- 已取消的会议不可恢复为有效状态（取消操作会保留历史记录，但不允许被重新激活）。
CREATE TRIGGER IF NOT EXISTS trg_meetings_cancelled_is_final
BEFORE UPDATE OF status ON meetings
WHEN OLD.status = 'cancelled' AND NEW.status <> 'cancelled'
BEGIN
    SELECT RAISE(ABORT, 'MEETING_CANCELLED_IMMUTABLE');
END;

-- ------------------------------------------------------------
-- 5. 参会人员（邀请与确认）
--    主键 (meeting_id, user_id) 保证同一员工在同一会议中仅一条记录。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS meeting_participants (
    meeting_id        INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    invitation_status TEXT    NOT NULL DEFAULT 'pending'
                      CHECK (invitation_status IN ('pending', 'accepted', 'declined')),
    invited_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    responded_at      TEXT,
    PRIMARY KEY (meeting_id, user_id),
    CHECK (
        (invitation_status = 'pending' AND responded_at IS NULL)
        OR (invitation_status IN ('accepted', 'declined') AND responded_at IS NOT NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_participants_user
    ON meeting_participants(user_id, invitation_status);
CREATE INDEX IF NOT EXISTS idx_participants_meeting_status
    ON meeting_participants(meeting_id, invitation_status);

-- ------------------------------------------------------------
-- 6. 会议签到
--    签到记录以 (meeting_id, user_id) 为唯一键，防止重复签到。
--    复合外键保证签到者一定是该会议的参会人员。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS attendances (
    meeting_id  INTEGER NOT NULL,
    user_id     INTEGER NOT NULL,
    check_in_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (meeting_id, user_id),
    FOREIGN KEY (meeting_id, user_id)
        REFERENCES meeting_participants(meeting_id, user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_attendances_meeting ON attendances(meeting_id, check_in_at);

-- 数据库层兜底：仅已接受邀请且会议有效时才允许写入签到记录。
CREATE TRIGGER IF NOT EXISTS trg_attendances_require_accepted
BEFORE INSERT ON attendances
WHEN NOT EXISTS (
    SELECT 1
    FROM meeting_participants mp
    JOIN meetings m ON m.id = mp.meeting_id
    WHERE mp.meeting_id = NEW.meeting_id
      AND mp.user_id = NEW.user_id
      AND mp.invitation_status = 'accepted'
      AND m.status = 'scheduled'
)
BEGIN
    SELECT RAISE(ABORT, 'ATTENDANCE_NOT_ALLOWED');
END;

-- ------------------------------------------------------------
-- 7. 会议纪要（与会议一对一）及待办事项（一对多）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS meeting_minutes (
    meeting_id  INTEGER PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
    content     TEXT    NOT NULL CHECK (length(trim(content)) BETWEEN 1 AND 20000),
    discussion  TEXT    NOT NULL DEFAULT '' CHECK (length(discussion) <= 20000),
    conclusions TEXT    NOT NULL DEFAULT '' CHECK (length(conclusions) <= 20000),
    created_by  INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS action_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER NOT NULL REFERENCES meeting_minutes(meeting_id) ON DELETE CASCADE,
    content    TEXT    NOT NULL CHECK (length(trim(content)) BETWEEN 1 AND 500),
    owner_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    position   INTEGER NOT NULL DEFAULT 0 CHECK (position >= 0),
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (meeting_id, position)
);

CREATE INDEX IF NOT EXISTS idx_action_items_meeting ON action_items(meeting_id, position);
CREATE INDEX IF NOT EXISTS idx_action_items_owner ON action_items(owner_id);

-- ------------------------------------------------------------
-- 8. 站内通知
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type       TEXT    NOT NULL
               CHECK (type IN ('invitation', 'meeting_updated', 'meeting_cancelled')),
    title      TEXT    NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 150),
    body       TEXT    NOT NULL DEFAULT '',
    meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    read_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_notifications_user
    ON notifications(user_id, read_at, created_at DESC);

-- ------------------------------------------------------------
-- 9. 登录会话（只保存令牌的 SHA-256 摘要）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_sessions (
    token_hash   TEXT    PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    expires_at   TEXT    NOT NULL,
    last_seen_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON user_sessions(expires_at);

-- ------------------------------------------------------------
-- 10. 查询视图
-- ------------------------------------------------------------

-- 会议总览：列表、详情、统计共用的聚合视图
CREATE VIEW IF NOT EXISTS v_meeting_summary AS
SELECT
    m.id,
    m.title,
    m.start_time,
    m.end_time,
    m.room_id,
    m.organizer_id,
    m.status,
    m.created_at,
    m.updated_at,
    m.cancelled_at,
    r.name     AS room_name,
    r.location AS room_location,
    r.capacity AS room_capacity,
    u.name     AS organizer_name,
    u.username AS organizer_username,
    u.department_id AS organizer_department_id,
    d.name     AS organizer_department,
    (SELECT COUNT(*) FROM meeting_participants p WHERE p.meeting_id = m.id) AS invitee_count,
    (SELECT COUNT(*) FROM meeting_participants p WHERE p.meeting_id = m.id AND p.invitation_status = 'pending') AS pending_count,
    (SELECT COUNT(*) FROM meeting_participants p WHERE p.meeting_id = m.id AND p.invitation_status = 'accepted') AS accepted_count,
    (SELECT COUNT(*) FROM meeting_participants p WHERE p.meeting_id = m.id AND p.invitation_status = 'declined') AS declined_count,
    (SELECT COUNT(*) FROM attendances a WHERE a.meeting_id = m.id) AS checked_in_count,
    EXISTS (SELECT 1 FROM meeting_minutes mm WHERE mm.meeting_id = m.id) AS has_minutes
FROM meetings m
JOIN rooms r ON r.id = m.room_id
JOIN users u ON u.id = m.organizer_id
LEFT JOIN departments d ON d.id = u.department_id;

-- 部门维度会议统计（全部时间、有效会议数，取消会议单列）
CREATE VIEW IF NOT EXISTS v_department_meeting_stats AS
SELECT
    d.id AS department_id,
    d.name AS department_name,
    (SELECT COUNT(*) FROM users u
      WHERE u.department_id = d.id AND u.role = 'employee' AND u.is_active = 1) AS employee_count,
    (SELECT COUNT(*) FROM meetings m JOIN users u ON u.id = m.organizer_id
      WHERE u.department_id = d.id AND m.status = 'scheduled') AS meeting_count,
    (SELECT COUNT(*) FROM meetings m JOIN users u ON u.id = m.organizer_id
      WHERE u.department_id = d.id AND m.status = 'cancelled') AS cancelled_count,
    (SELECT COUNT(*) FROM attendances a
      JOIN meetings m ON m.id = a.meeting_id
      JOIN users u ON u.id = m.organizer_id
      WHERE u.department_id = d.id) AS checked_in_count
FROM departments d;

-- 会议室使用统计（全部时间，仅统计有效会议）
CREATE VIEW IF NOT EXISTS v_room_usage_stats AS
SELECT
    r.id AS room_id,
    r.name AS room_name,
    r.location AS room_location,
    r.capacity,
    r.is_active,
    COUNT(m.id) AS meeting_count,
    COALESCE(CAST(ROUND(SUM(
        CASE WHEN m.id IS NOT NULL
             THEN (julianday(m.end_time) - julianday(m.start_time)) * 1440
             ELSE 0 END
    )) AS INTEGER), 0) AS booked_minutes
FROM rooms r
LEFT JOIN meetings m ON m.room_id = r.id AND m.status = 'scheduled'
GROUP BY r.id;
