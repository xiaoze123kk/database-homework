# 企业会议管理系统后端只读审查与对抗性测试报告

> **修复状态更新（主代理，2026-12-20 晚）**
> - 严重 1 已修复：`parse_local_datetime` / `parse_date` 统一限制业务年份为 2000–2100（非法输入返回 422 `VALIDATION_ERROR`，不再写入）；`schema.sql` 增加 meetings 年份 CHECK 兜底；新增回归测试覆盖“极端日期不落库”与“非法日期查询不 500”。
> - 中等 1 已修复：会议室日程与可用性接口对“未组织、未受邀”的会议脱敏——日程仅显示“内部会议 / 其他员工”并标记 `restricted=true`，保留占用时段；可用性冲突仅返回起止时间，不返回会议标题/组织者/id。管理员、组织者、受邀人仍可见完整信息；新增脱敏回归测试。
> - 轻微 1（超长数字路径参数返回 500）未改动，列为已知轻微问题；并发 TOCTOU 未实跑项仍作为已知风险保留。
> - 修复后后端测试：39 项全部通过（`python -m unittest backend.tests.test_services backend.tests.test_api`）。
>
> 以下为审查时的原始发现与证据，供追溯。

- 审查日期：2026-12-20
- 审查对象：`C:\Users\Lenovo\Desktop\数据库综合实验` 的 Python 标准库 HTTP 后端与 SQLite 数据库
- 审查角色：独立 QA（仅只读审查与本目录外的临时测试，不直接修复代码）
- 约束遵守情况：未修改 `backend/`、`database/`、`frontend/` 下任何源码或 `database/meeting.db`；未访问 8000/8001/8010 上的服务。只写入了本报告与 `._work/qa-backend/` 下的测试脚本、日志。测试服务使用进程内 `create_server` 绑定 `127.0.0.1:8022` 和临时数据库，未使用 8010；测试结束已关闭，8022 无残留监听。

## 一、审查范围与方法

### 1. 静态审查

完整阅读了：

- `database/schema.sql`：表约束、唯一键、复合外键、防重叠触发器、取消不可恢复触发器、签到触发器及统计视图。
- `backend/api.py`、`backend/db.py`、`backend/config.py`、`backend/errors.py`、`backend/security.py`、`backend/timeutil.py`、`backend/seed.py`、`backend/__main__.py`。
- `backend/services/` 下 `common.py`、`users.py`、`rooms.py`、`organization.py`、`meetings.py`、`minutes.py`、`notifications.py`、`statistics.py`。
- 既有测试 `backend/tests/test_services.py`、`backend/tests/test_api.py`。

重点检查了：认证与角色、禁用账号立即失效、PBKDF2 存储、会议室重叠与会话边界、会议可见性、参会人管理与邀请状态、改期/改室重置与通知、签到窗口和签到码、纪要权限和时点、通知归属、统计权限、SQL 注入、隐私字段、极端输入和事务边界。

### 2. 动态测试

- 运行现有 37 个 `unittest` 回归测试。
- 在 `._work/qa-backend/` 内创建独立临时数据库和独立脚本：
  - `probe_extreme.py`：服务层直接验证极端日期、日期查询上限与事务提交后的序列化异常。
  - `http_confirm.py`：启动独立 HTTP 服务（127.0.0.1:8022）验证越权读取、极端日期持久化污染、超长路径参数。
- 所有临时数据库均位于 `TemporaryDirectory` 中，脚本退出后自动清理；无残留测试库或服务进程。

> 说明：下面的“已确认问题”均有代码位置和实际运行证据。“并发/一致性静态风险”只完成了代码路径分析，未做确定性并发复现，因此单列，不冒充已实跑结论。

## 二、结论摘要

- 已确认 **严重 1 项**：任意登录员工可提交极端年份的会议，请求返回 500 但数据已提交；之后管理员及所有受邀人的会议列表/工作台持续 500。
- 已确认 **中等 1 项**：普通员工可通过会议室日程/可用性接口读取未组织、未受邀会议的标题、时间、组织者，与“普通员工只能看到自己组织或受邀的会议”冲突；既有测试反而固化了该行为。
- 已确认 **轻微 2 项**：极端日期查询可触发 500；超长数字路径 ID 触发 500。
- 另发现若干 **未做动态复现的并发 TOCTOU 风险**（尤其邀请回复的校验在事务外），建议优先修复并补并发测试。
- 现有 37 项测试全部通过；但没有覆盖 0001 年极端日期，并且把会议室日程/可用性显示他人会议标题的行为写成了断言。

## 三、已确认的问题

### 严重 1：极端日期会议可持久化污染数据，并使管理员和受邀人的会议列表/工作台持续 500

**现象**

在独立 HTTP 测试库中，普通员工 `zhangwei` 向 `POST /api/meetings` 提交：

```json
{
  "title": "QA极端日期-0001",
  "start_time": "0001-01-01T00:00:00",
  "end_time": "0001-01-01T01:00:00",
  "room_id": 1,
  "invitee_ids": [所有启用账号的 id]
}
```

- 接口返回 `500 INTERNAL_ERROR`。
- 但事务已经提交：数据库中确实存在 `id=12`、`title=QA极端日期-0001`、`start_time=0001-01-01T00:00:00` 的记录。
- 随后 `GET /api/dashboard` 与 `GET /api/meetings?page_size=50`：
  - `zhangwei`（组织者）：均 500；
  - `wugang`（受邀人）：均 500；
  - `admin`（管理员，可见全部会议）：均 500。
- 服务端异常栈为 `OverflowError: date value out of range`，位置依次为 `meetings.py:483`（创建后构建详情）以及 `meetings.py:235`（列表序列化），由 `statistics.py:223` → `meetings.py:362` 进入。
- 即使不邀请任何人，管理员和该组织者的列表也会被这条记录破坏；邀请全部启用账号后，所有受邀员工的工作台/会议列表都无法加载。

**位置**

- `backend/timeutil.py:39-54`：`parse_local_datetime` 只校验 ISO 可解析，没有业务年份/范围限制。
- `database/schema.sql:80-85`：`start_time`/`end_time` 的 CHECK 只要求 `YYYY-MM-DDTHH:MM:SS` 字符串形状，`0001` 年合法；`:97` 仅要求 `end_time > start_time`。
- `backend/services/meetings.py:234-236`（`_serialize_summary`）、`:481-483`（`_build_detail`）：无条件执行 `start_dt - timedelta(minutes=30)`；`0001-01-01T00:00:00` 减 30 分钟超出 `datetime.MINYEAR`。
- `backend/services/meetings.py:588-616`：`create_meeting` 先提交事务，再在返回处调用 `_build_detail`；异常发生在提交之后，因此出现“500 但已写入”。
- `backend/services/meetings.py:691-746` 的 `update_meeting` 有同样问题：更新提交后调用 `_build_detail`。
- `backend/services/meetings.py:362` 的列表序列化、`backend/services/statistics.py:223-236` 的工作台调用会把异常扩散到所有可见该会议的调用方。
- 同源输入边界问题还存在于：
  - `backend/services/rooms.py:175-180`：`from_date=9999-12-31` 且未给 `to_date` 时，`start_date + timedelta(days=7)` 上溢；
  - `backend/services/meetings.py:332-334`：`date_to=9999-12-31` 调用 `day_after_start_str`；
  - `backend/services/statistics.py:35-37`：同上；
  - `backend/timeutil.py:70-71` 的 `day_after_start_str` 对 `9999-12-31` 加一天上溢。服务层直接探针确认这三处均抛出 `OverflowError`（未另起 HTTP 用例）。

**复现**

```powershell
$py = 'C:\Users\Lenovo\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py ._work\qa-backend\probe_extreme.py
& $py ._work\qa-backend\http_confirm.py
```

`probe_extreme.py` 的实测输出（独立临时库）：

```text
CREATE EXCEPTION OverflowError date value out of range
PERSISTED [{'id': 12, 'title': '极端日期测试', 'start_time': '0001-01-01T00:00:00', ...}]
ADMIN LIST EXCEPTION OverflowError date value out of range
ZHANG LIST EXCEPTION OverflowError date value out of range
room_schedule max from EXCEPTION OverflowError date value out of range
list date_to max EXCEPTION OverflowError date value out of range
overview date_to max EXCEPTION OverflowError date value out of range
```

`http_confirm.py` 的实测输出：

```text
create_status: 500
create_response: {"error":{"code":"INTERNAL_ERROR","message":"服务器内部错误"}}
persisted_row: {"id":12,"title":"QA极端日期-0001","start_time":"0001-01-01T00:00:00","end_time":"0001-01-01T01:00:00"}
followup_status: zhangwei_dashboard 500, zhangwei_meetings 500,
                 wugang_dashboard 500, wugang_meetings 500,
                 admin_dashboard 500, admin_meetings 500
```

**影响**

- 任意普通员工无需管理员权限即可持久化一条“毒会议”记录，使管理员和所有受邀人的核心会议列表、工作台不可用；如果邀请全体活跃账号，则全体活跃用户的上述页面持续 500。
- 请求返回 500 但数据已创建，调用方无法从响应判断是否成功； organizer 也可能因无法打开列表而难以发现/修复。
- 属于输入验证缺失、事务提交与响应构建顺序不当叠加造成的持续性拒绝服务。当前证据未显示可借此直接读取或修改其他业务数据，但可用性影响明确且持久。

**建议**

1. 统一在入口层限制会议时间的业务范围（例如年份 `2000..2100`，或至少保证 `start_time >= 0001-01-01T00:30:00` 且结束时间在可计算范围内），并校验 `date_to`/`from_date` 的边界。
2. 对 `check_in_open_at` 计算做好下溢保护；列表/详情序列化不应因单条记录抛出未捕获异常而导致整个会话列表 500。
3. 不要先提交再构建返回体：可将详情构建移入事务或改为先校验后写入；对 `create_meeting`/`update_meeting` 的响应组装异常做补偿或保证其不会失败。
4. 为 `0001-01-01T00:00:00`、`0001-01-01T00:29:59`、`9999-12-31` 日期筛选、`room schedule` 最大日期补充回归测试；增加数据库层年份范围 CHECK 作为兜底。

---

### 中等 1：普通员工可通过会议室日程/可用性接口读取未授权会议信息

**现象**

用普通员工 `wugang` 的令牌实测（独立 HTTP 服务，种子数据，`wugang` 未组织且未受邀的会议）：

- `GET /api/meetings/1` → `403`（详情权限正常拒绝），会议列表也不包含该会议。
- `GET /api/rooms/2/schedule?from=2026-12-20&to=2026-12-20` → `200`，`items` 中直接返回：
  - `id=1`、`title=第四季度项目复盘会`、`start_time=2026-12-20T21:05:00`、`end_time=2026-12-20T22:05:00`、`status=scheduled`、`organizer_name=王芳`。
- `GET /api/rooms/availability?start_time=2026-12-20T21:05:00&end_time=2026-12-20T22:05:00` → `200`，该会议室返回 `available=false`，`conflict` 中包含 `id=1`、`title=第四季度项目复盘会`、`start_time`、`end_time`。

既有测试也把这一行为写成期望：`backend/tests/test_services.py:352` 断言普通员工 Alice 在可用性结果中读到 Bob 组织的会议标题；`:369-375` 断言普通员工可读取会议室日程条目。因此它不是偶发遗漏，而是当前实现的既定接口行为，但与本次需求“普通员工只能看到自己组织或受邀的会议”直接冲突。

**位置**

- `backend/services/rooms.py:162-199`：`room_schedule` 按 `room_id` 查询所有 `scheduled` 会议，未按 `actor` 的会议可见范围过滤；`:181-189` 直接返回 `id/title/start_time/end_time/organizer_name`。
- `backend/services/rooms.py:202-243`：`availability` 对任意登录用户返回每个会议室的冲突会议 `id/title/start/end`（`:230-242`）。
- `backend/api.py:213-226`、`:248-256`：两个接口只要求登录，没有任何角色/受邀关系校验。
- 对照：`backend/services/meetings.py:285-291` 的会议列表正确应用了非管理员的“组织者或参会人”限制。

**复现**

```powershell
& $py ._work\qa-backend\http_confirm.py
```

输出中的 `LEAK` 行即为实测结果：`detail_status=403`，但 `schedule_status=200` 且返回完整标题/组织者；`availability_status=200` 且 `conflict.title` 可读。完整输出见 `._work/qa-backend/http-confirm.stdout.log`。

**影响**

- 任意登录员工可枚举任意活跃会议室在任意日期范围内的会议标题、时间、组织者，越过“仅自己组织或受邀”的会议可见性规则；可被用于了解未公开的会议安排、人员活动或社工攻击。
- 泄露范围限于会议元数据，不包含会议正文/议程、参会名单、签到码、签到时间或纪要；没有发现通过该接口直接修改数据的路径。
- 为满足日程“显示占用”的交互，可以在不暴露完整敏感字段的前提下返回“占用/空闲”或对普通员工仅返回必要的时间段。

**建议**

- 产品与测试先确认规则：若严格执行“只能看到自己组织或受邀的会议”，`room_schedule` 对普通员工只返回其可见会议；`availability` 对不可见冲突仅返回 `available=false` 和粗粒度占用信息，不返回 `id/title/organizer_name`。管理员/会议组织者/受邀人可保留详细信息。
- 同步调整既有测试 `test_services.py:352` 与 `:369-375`，否则修复会与现有断言冲突。
- 如确需保留标题用于冲突提示，应在需求中明确“会议室占用标题属于公司公开信息”，并限制其他字段。

---

### 轻微 1：超长数字路径参数返回 500 而非 400/404

**现象与位置**

- `GET /api/meetings/` 后接 5000 个 `9`，使用管理员令牌请求，HTTP 返回 `500 INTERNAL_ERROR`（实测 `huge_id_status=500`）。
- `backend/api.py:85-86` 的 `_param` 直接调用 `int(ctx.params[index])`；Python 3.12 对超过 4300 位的十进制字符串抛出 `ValueError`（整数转换位数限制），`backend/api.py:546-551` 的通用异常捕获只返回 500。
- 路由匹配 `(\d+)`（`backend/api.py:286` 等）不限制路径数字长度，认证后可触发。

**复现**

```powershell
& $py ._work\qa-backend\http_confirm.py
# 输出中 "huge_id_status": 500
```

**影响**

- 单次恶意请求可造成 500 错误和异常日志噪声；不造成数据损坏，不导致进程崩溃。属于输入校验和错误码不规范。

**建议**

- `_param` 捕获 `ValueError`/限制最大长度（例如最多 18 位），超限返回 `404`/`422`；或调整路由正则为有界长度。
- 补充超长路径 ID 的 API 用例。

---

## 四、未完成动态复现的并发/一致性风险（静态审查）

以下问题由代码可见的 TOCTOU/事务边界直接推出，但本次因时间原因未运行确定性并发脚本，**不计入上述已确认问题**。建议修复时一并处理。

1. **`respond_invitation` 的校验在事务外，可破坏“已签到不可改回复”/改期重置等规则**
   - `backend/services/meetings.py:799-818`：取消状态、会议结束时间、是否已签到均在事务外查询；
   - `:819-826`：只有实际更新时才进入 `BEGIN IMMEDIATE`，进入后不再复查。
   - 可能的交错：参会人先读到“未签到”，另一连接完成签到（`:929-978` 在事务内写入），随后该请求在事务中把邀请状态改为 `declined`。数据库没有“有签到记录则禁止把 accepted 改为 declined”的触发器（`schema.sql:198-211` 只约束签到 INSERT），最终会出现“declined 但存在 attendance”的数据不一致，绕过“已签到不可改回复”。
   - 另一交错：组织者改期（`:723-741` 将全部人重置 pending）先提交，随后并发回复把状态改回 accepted，绕过“改期后重置为 pending”；也可能在取消已提交后仍写入 accepted/declined。
   - 建议：把状态/结束时间/签到存在性/当前参会关系的读取和更新放进同一个 `BEGIN IMMEDIATE` 事务，在同一写锁内复查；必要时在数据库层补充约束或条件 UPDATE。

2. **取消会议的重复提交/并发取消**
   - `backend/services/meetings.py:758-761` 在事务外检查 `existing["status"]`；`:762-768` 仅在 `BEGIN IMMEDIATE` 后直接 UPDATE，未复查状态。
   - 两个并发取消请求可能都通过外层检查：后一个把已取消记录再次置为 cancelled、覆盖 `cancelled_at`/`cancelled_by`，并再次发送取消通知；通知中的标题/时间还可能使用外层读到的旧值（与并发改期交错时）。
   - 建议：事务内重新读取会议并确认仍为 scheduled 后再更新、发送通知；对取消更新使用 `WHERE status='scheduled'` 并检查影响行数。

3. **纪要创建/修改与并发改期**
   - `backend/services/meetings.py:60-63` 在事务外检查 `now_s < end_time`；`:94-97` 进入事务后仅复查 canceled，不复查结束时间。
   - 若组织者先通过 `update_meeting` 把已结束会议改到未来，再让已通过外层时点检查的 `save_minutes` 进入事务，纪要可被写入尚未结束的会议，违反“会议结束后才可创建/修改”。
   - 建议：事务内重新读取会议，同时校验 organizer、未取消、`end_time <= now` 后再写入。

4. **签到时间/窗口依赖事务外的 `now`**
   - `backend/services/meetings.py:926-929`：`current` 和 `occurred` 在 `BEGIN IMMEDIATE` 之前计算；若连接在 `BEGIN IMMEDIATE` 上等待写锁（`busy_timeout` 约 5 秒），实际写入发生在结束时刻之后，仍会使用等待前的 `now` 通过窗口判断并记录更早的 `check_in_at`。
   - 这更接近“请求开始时刻 vs 实际提交时刻”的口径问题，是否构成缺陷建议产品确认；但 `check_in_at` 是“实际签到时间”，最好在获得写锁后重新取时并校验边界。
   - 同样，`save_minutes` 的 `occurred` 在事务外计算。若严格要求实际发生时间，也应在事务内取时。

5. **重复/并发删除参会人**
   - `backend/services/meetings.py:895-913` 的存在性检查在事务外，两个并发 DELETE 可能都返回 200（第二次删除 0 行后仍构建详情）；与取消并发时也可能在取消后删除名单。数据通过外键级联保持一致，但响应语义不严格。

## 五、已覆盖且未发现反例的对抗场景

以下由既有测试、HTTP 实测和静态审查覆盖，未发现与需求冲突的确凿问题：

- **认证/账号**：无注册接口；密码使用 PBKDF2-SHA256（260,000 次，随机盐）；`users`/认证响应未返回 `password_hash`；禁用账号后旧会话立即失效且无法登录；普通员工不能创建/修改/禁用/重置账号；最后一名管理员保护和禁止自禁用逻辑存在；重置/修改密码会清理会话。
- **权限与隐私字段**：普通员工对他人的会议详情返回 403；列表按组织者/参会关系过滤；非管理者详情中 `check_in_code` 为 `null`，其他参会人的 `check_in_at` 被剔除，仅保留是否签到；`check_in` 错误 `ALREADY_CHECKED_IN` 只回显本人的签到时间；通知列表/标记已读只按本人 `user_id` 过滤，管理员也不能读他人通知；`/api/statistics/overview` 非管理员 403；管理员不是纪要组织者时只能读不能写。
- **会议室与冲突**：数据库触发器与 `BEGIN IMMEDIATE` 共同防重叠；相邻时间不算冲突；取消会议释放时段；更新时排除自身；既有测试覆盖包含/被包含/部分重叠/首尾相接/取消后复用；直接 SQL 插入重叠也被触发器拒绝。
- **邀请与改期**：显式+部门邀请去重；新邀请仅启用账号，停用账号被拒绝；同会议同一员工主键唯一；取消会议保留参会记录且释放会议室；仅改文字不改确认状态；时间/会议室变化会清空签到、重置所有参会人为 pending 并发送变更通知；改期保留会议自身不冲突；邀请/取消/改期通知均在事务内创建。
- **签到**：仅 accepted 可签到；pending/declined/非受邀/组织者非受邀均被拒绝；错误签到码、取消会议、重复签到、未到窗口/已结束均被拒绝；开始前 30 分钟（含）开放、结束时刻（不含）关闭有服务层边界测试；签到码大小写/分隔符归一化；数据库触发器要求 accepted 且 scheduled。
- **纪要**：仅组织者可创建/修改，管理员和参会人只读；未结束/已取消会议不可写；待办按责任人保存、更新全量替换且责任人无效时事务回滚；未受邀者不可查看。
- **统计**：管理员全局统计、日期筛选、邀请/到会率口径通过现有测试；普通员工访问统计总览被拒绝。

补充说明（需求口径待产品确认，未列为已确认缺陷）：

- `GET /api/dashboard` 对普通员工返回全公司口径的 `today_meeting_count`、`active_employee_count`、`active_room_count`（`backend/services/statistics.py:254-268`、`:293-300`）。这是前端工作台展示的汇总数字，不包含个人身份信息；若“统计为管理员全局统计”严格适用于所有接口，则这三项也应对普通员工改为个人/可见范围口径。
- 当前只有会议时间/会议室变化才发送 `meeting_updated`（`backend/services/meetings.py:686-690`、`:723-741`）；仅改标题/内容不发任何通知。需求“修改/取消的权限与通知”是否要求纯文字修改也通知，建议明确定义；若要求，则属于覆盖缺口。
- `_department_member_ids`（`backend/services/meetings.py:108-114`）只过滤启用账号，未按 `role='employee'` 过滤；种子数据中管理员属于行政管理部，因此按该部门邀请会把管理员加入参会人。既有数据明确允许邀请管理员，这是否符合“按部门邀请员工”的口径需确认。

## 六、运行过的命令与结果

环境：使用 DSH 提供的 Python，Python 3.12.14；工作目录为项目根目录。未使用系统 `python`（不在 PATH）。

### 1. 现有回归测试

```powershell
$py='C:\Users\Lenovo\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
& $py -m unittest backend.tests.test_services backend.tests.test_api
```

结果：

```text
Ran 37 tests in 8.223s
OK
```

日志：`._work/qa-backend/existing-tests.log`。回归通过，但其中 `test_services.py:352`、`:369-375` 正是在断言“普通员工能读取他人会议标题/日程”，属于与需求规则的冲突点，不应视为该需求已被满足。

### 2. 极端日期服务层探针

```powershell
$env:PYTHONIOENCODING='utf-8'
& $py ._work\qa-backend\probe_extreme.py 2>&1 | Tee-Object ._work\qa-backend\probe-extreme.log
```

结果：`CREATE EXCEPTION OverflowError`，记录仍持久化；管理员/组织者列表均 `OverflowError`；`room_schedule max from`、`list date_to max`、`overview date_to max` 均 `OverflowError`。日志：`._work/qa-backend/probe-extreme.log`。

### 3. 独立 HTTP 对抗确认（127.0.0.1:8022）

```powershell
& $py ._work\qa-backend\http_confirm.py 2> ._work\qa-backend\http-confirm.stderr.log | Tee-Object ._work\qa-backend\http-confirm.stdout.log
```

脚本自行创建临时 SQLite 库、启动服务并在 `finally` 中 `shutdown`/`server_close`/`join`。结果：

- `LEAK`：`wugang` 对会议 1 详情 403，但 `/api/rooms/2/schedule`、`/api/rooms/availability` 均 200 并泄露标题/时间/组织者；
- `EXTREME_DATE`：创建返回 500 但 `id=12` 持久化；`zhangwei`、`wugang`、`admin` 的 dashboard 与 meetings 均为 500；
- `huge_id_status=500`；
- 退出后检查 8022 无监听；未触碰 8000/8001/8010。

日志：`._work/qa-backend/http-confirm.stdout.log`、`http-confirm.stderr.log`（含 `meetings.py:483`、`:235` 的 `OverflowError` 栈）。

### 4. 测试局限

- 未做压力测试/长时间稳定性测试，未做自然调度下的并发实测；第四节为静态风险，不等于已实跑复现。
- 未审查前端实现、浏览器交互或课程文档全部文字；本报告仅针对给定的后端业务规则与源码。
- 未修改任何源码、数据库或现有测试；修复建议需由开发方实施后重新回归，尤其需同步调整把越权元数据暴露写成期望的测试断言。
