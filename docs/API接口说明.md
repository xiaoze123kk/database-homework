# 会序 · 企业内部会议管理系统 API 接口说明

> 本文依据 `backend/api.py`、`backend/services/*.py`、`backend/errors.py`、`backend/security.py`、`database/schema.sql` 以及现有测试整理。接口以当前代码行为为准；示例中的时间、编号和令牌为说明用途的示例数据。

## 1. 概述

### 1.1 服务地址与通用约定

- **API 前缀（Base URL）**：`/api`。默认服务地址为 `http://127.0.0.1:8010`，完整地址即 `http://127.0.0.1:8010/api`；端口可通过 `--port` 或环境变量 `MEETING_PORT` 修改。
- **协议与编码**：HTTP/1.1，请求与响应均为 UTF-8 JSON。除健康检查等少数接口外，请求体为 JSON 对象；带请求体时发送 `Content-Type: application/json`。
- **请求体上限**：默认 `1 MiB`（1,048,576 字节，可由 `MEETING_MAX_BODY_BYTES` 调整）；超过时返回 `413 PAYLOAD_TOO_LARGE`。非法 JSON 返回 `400 INVALID_JSON`。
- **路径**：除根路径外，末尾 `/` 会被忽略；路径中的 ID 为十进制数字。接口不存在返回 `404 NOT_FOUND`；路径存在但方法不匹配返回 `405 METHOD_NOT_ALLOWED`。
- **成功响应**：直接返回资源对象或 `{ "items": [...] }`，**没有** `data` 包装层。创建成功返回 `201`，其余成功通常返回 `200`，响应 `Content-Type: application/json; charset=utf-8`。
- **时间约定**：
  - 会议的开始/结束时间、`server_now`、`generated_at`、`check_in_open_at`、`check_in_window.opens_at/closes_at`、`range.from/to` 使用**北京时间（UTC+8）的本地时间**，格式为 `YYYY-MM-DDTHH:MM:SS`（无时区后缀）。
  - `created_at`、`updated_at`、`cancelled_at`、`invited_at`、`responded_at`、`check_in_at`、通知的 `created_at/read_at`、`expires_at`、`server_utc` 为 **UTC**，格式为 `YYYY-MM-DDTHH:MM:SSZ`。
  - 提交会议时间可使用 `YYYY-MM-DDTHH:mm`、`YYYY-MM-DDTHH:mm:ss`、空格分隔写法或带 `Z`/时区偏移的 ISO 时间；带时区的输入会换算为北京时间，响应统一为秒级本地时间。查询日期参数使用 `YYYY-MM-DD`。**业务年份统一限制为 2000–2100**，超出范围返回 422 `VALIDATION_ERROR`（不落库）。
- **整数字段**：业务层接受 JSON 整数、值为整数的浮点数及可解析的数字字符串（布尔值会被拒绝）；ID 类字段要求正整数。请求体中的数组 ID 字段去重并保留首次出现顺序，最多 500 项。
- **布尔字段**：查询参数中的开关按 `1/true/yes/on`（忽略大小写）视为真，其余为假；JSON 请求体的开关只接受布尔值或 `0/1`（省略时的默认值因接口而异，见各接口说明，尤其 `PATCH /users/{id}/status`）。
- **权限记号**：`公开` 无需令牌；`登录` 需有效令牌；`管理员` 仅 `role=admin`；`仅组织者/管理员` 指会议组织者本人或任意管理员。

### 1.2 鉴权

除 `GET /api/health` 与 `POST /api/auth/login` 外，所有接口均须携带：

```http
Authorization: Bearer <token>
```

- 令牌由登录接口签发，为不透明随机串；服务端数据库只保存令牌的 SHA-256 摘要，默认有效期 24 小时（`MEETING_TOKEN_TTL_HOURS`）。
- 缺少令牌、格式错误、过期、已退出登录、账号被停用或密码被重置后，受保护接口返回 `401 UNAUTHENTICATED`。
- 账号有 `admin`（系统管理员）与 `employee`（普通员工）两种角色。所有登录用户都可发起会议并管理自己组织的会议；管理员可管理任意会议、维护组织/会议室/员工、查看全局统计。
- 退出登录只注销当前令牌；修改密码保留当前令牌并注销该用户的其他会话；管理员重置密码或停用账号会注销该用户全部会话。

### 1.3 成功与错误包络

成功响应示例：

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 8,
  "total_pages": 0,
  "server_now": "2026-09-16T10:15:00"
}
```

失败响应统一为：

```json
{
  "error": {
    "code": "ROOM_CONFLICT",
    "message": "该时间段与会议“产品评审”的会议室预约冲突，请调整时间或更换会议室",
    "details": {
      "id": 12,
      "title": "产品评审",
      "start_time": "2026-09-16T10:00:00",
      "end_time": "2026-09-16T11:00:00"
    }
  }
}
```

- `error.code` 为稳定的业务错误码；`error.message` 为可直接展示的中文说明。
- `details` 仅在服务端提供了详情时出现（例如冲突会议、字段级补充信息）；没有详情时**不包含该键**。
- `error.details` 不是固定字段，不建议依赖其结构做通用逻辑。

| HTTP | 错误码 | 含义 / 常见场景 |
|---|---|---|
| 400 | `INVALID_JSON` | 请求体不是合法 JSON |
| 400 | `INVALID_CONTENT_LENGTH` | `Content-Length` 非法或为负 |
| 400 | `CHECK_IN_CODE_INVALID` | 签到码不存在（格式有效但查无此码） |
| 401 | `UNAUTHENTICATED` | 未登录、令牌缺失/失效/过期，或当前账号已停用 |
| 401 | `INVALID_CREDENTIALS` | 登录账号或密码错误 |
| 403 | `FORBIDDEN` | 角色、会议管理权、会议访问权、纪要查看/编辑权不足 |
| 403 | `ACCOUNT_DISABLED` | 账号密码正确但已被停用 |
| 403 | `NOT_INVITED` | 签到码对应会议的参会名单中没有当前用户 |
| 403 | `NOT_ACCEPTED` | 当前用户在名单中但邀请状态不是 `accepted`，不能签到 |
| 404 | `NOT_FOUND` | 资源不存在，或无权查看的停用会议室/会议纪要等按不存在处理 |
| 405 | `METHOD_NOT_ALLOWED` | 路径存在但 HTTP 方法不支持 |
| 409 | `ROOM_CONFLICT` | 同一会议室的有效会议时间重叠 |
| 409 | `DUPLICATE_DEPARTMENT` / `DUPLICATE_ROOM` | 部门/会议室名称重复（大小写不敏感） |
| 409 | `DUPLICATE_USERNAME` / `DUPLICATE_EMPLOYEE_NO` / `DUPLICATE_EMAIL` | 登录账号、工号或非空邮箱重复 |
| 409 | `MEETING_CANCELLED` | 会议已取消，不能修改、取消、回复、签到、调整参会人或写纪要 |
| 409 | `MEETING_ENDED` | 会议已结束，不能修改邀请回复 |
| 409 | `MEETING_NOT_ENDED` | 会议尚未结束，不能创建/修改纪要 |
| 409 | `ALREADY_CHECKED_IN` | 已签到，不能重复签到或再修改邀请回复 |
| 409 | `CHECK_IN_NOT_OPEN` | 尚未到签到开放时间（开始前 30 分钟） |
| 409 | `CHECK_IN_CLOSED` | 已到/超过会议结束时间，签到关闭 |
| 409 | `CANNOT_DISABLE_SELF` | 管理员试图禁用自己的账号 |
| 409 | `LAST_ADMIN` | 禁用后系统将没有启用的管理员 |
| 413 | `PAYLOAD_TOO_LARGE` | 请求体超过大小上限 |
| 422 | `VALIDATION_ERROR` | 必填字段缺失、类型/长度/格式/枚举/外键/业务表单校验失败 |
| 500 | `INTERNAL_ERROR` | 未预期的服务器错误 |
| 503 | `DATABASE_BUSY` | SQLite 正被占用（短暂重试可能成功） |

### 1.4 演示账号（仅用于课程演示）

| 角色 | 账号 | 密码 | 说明 |
|---|---|---|---|
| 管理员 | `admin` | `Admin@123456` | 全局管理、员工/部门/会议室维护、统计；可查看全部会议 |
| 普通员工 | `zhangwei` | `Emp@123456` | 有进行中会议可签到、有待确认邀请，也组织过历史会议 |

> 另有 `lina`、`wangfang` 等演示员工，密码同样为 `Emp@123456`；`hejun` 为停用账号，用于演示无法登录、不能被邀请。以上仅用于课程演示，正式使用前请重置密码。

### 1.5 模块与接口计数

| 模块 | 接口数 | 本文位置 |
|---|---:|---|
| 健康检查与认证 | 5 | §2 |
| 部门 | 4 | §3 |
| 员工 | 5 | §4 |
| 会议室 | 5 | §5 |
| 会议 | 5 | §6 |
| 参会人员 / 邀请回复 | 3 | §7 |
| 签到 | 1 | §8 |
| 会议纪要 | 2 | §9 |
| 通知 | 3 | §10 |
| 工作台 / 统计 | 2 | §11 |
| **合计** | **35** | 含健康检查 1 个；业务接口 34 个 |

---

## 2. 健康检查与认证

### 2.1 `GET /api/health` — 健康检查（公开）

无路径/查询参数、无请求体。成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `status` | string | 固定为 `ok` |
| `service` | string | 固定为 `huixu-meeting-api` |
| `version` | string | 后端版本，当前 `1.0.0` |
| `server_now` | string | 服务器当前北京时间（本地时间字符串） |
| `server_utc` | string | 服务器当前 UTC 时间（`Z` 结尾） |

主要错误：`500 INTERNAL_ERROR`。

### 2.2 `POST /api/auth/login` — 登录（公开）

请求体字段：

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `username` | 是 | string，去除首尾空白后非空，最长 64 | 登录账号；查询时大小写不敏感 |
| `password` | 是 | string，非空 | 密码（登录时不应用新建密码的强度规则） |

成功响应（`200`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `token` | string | 访问令牌，后续放入 `Authorization: Bearer <token>` |
| `token_type` | string | 固定 `Bearer` |
| `expires_at` | string | 令牌过期时间（UTC） |
| `user` | object | 当前用户公开信息，字段见 §4 的 `User` 表 |

主要错误：`401 INVALID_CREDENTIALS`（账号不存在或密码错误）；`403 ACCOUNT_DISABLED`（密码正确但账号停用）；`422 VALIDATION_ERROR`；`400 INVALID_JSON`。停用判定在密码校验之后，因此停用账号输入错误密码仍返回 `INVALID_CREDENTIALS`。

### 2.3 `POST /api/auth/logout` — 退出登录（登录）

无参数、无请求体。成功响应：`{ "ok": true }`。注销当前令牌；再次使用该令牌返回 `401 UNAUTHENTICATED`。

### 2.4 `GET /api/auth/me` — 当前登录用户（登录）

无参数。成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `user` | object | 当前用户公开信息（`User`） |
| `unread_notifications` | integer | 当前用户未读通知数 |
| `server_now` | string | 服务器当前北京时间 |

主要错误：`401 UNAUTHENTICATED`。

### 2.5 `POST /api/auth/change-password` — 修改本人密码（登录）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `current_password` | 是 | string，非空 | 当前密码 |
| `new_password` | 是 | string，长度 8–64，且至少包含一个字母和一个数字 | 新密码；不能与当前密码相同 |

成功响应：`{ "ok": true, "message": "密码修改成功" }`。成功后当前令牌仍有效，该用户的其他登录会话全部失效。

主要错误：`422 VALIDATION_ERROR`（当前密码不正确、新密码不合规或与旧密码相同）；`401 UNAUTHENTICATED`。

---

## 3. 部门

**部门对象**（`Department`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 部门 ID |
| `name` | string | 部门名称，1–50 字符，大小写不敏感唯一 |
| `description` | string | 部门描述，≤500 字符，可为空串 |
| `employee_count` | integer | 该部门下**启用账号数**（包含归属该部门的启用管理员，不只统计 `employee` 角色） |
| `created_at` | string | 创建时间（UTC） |
| `updated_at` | string | 更新时间（UTC） |

### 3.1 `GET /api/departments` — 部门列表（登录）

无参数。成功响应：`{ "items": Department[] }`，按 `id` 升序。主要错误：`401 UNAUTHENTICATED`。

### 3.2 `POST /api/departments` — 新增部门（管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `name` | 是 | string，去除首尾空白后 1–50 字符 | 部门名称，唯一（大小写不敏感） |
| `description` | 否 | string，≤500 字符 | 默认空串 |

成功响应：`201`，返回新建的 `Department` 对象。

主要错误：`403 FORBIDDEN`；`409 DUPLICATE_DEPARTMENT`；`422 VALIDATION_ERROR`。

### 3.3 `GET /api/departments/{department_id}` — 部门详情及成员（登录）

路径参数：`department_id`（整数）。

成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `department` | object | `Department` 对象 |
| `employees` | array | 该部门用户公开信息数组（`User`，按启用状态、角色、工号排序） |

- 管理员调用时成员列表包含停用账号；普通员工调用时只含启用账号。
- 成员按 `department_id` 过滤，**包括归属该部门的管理员**。

主要错误：`404 NOT_FOUND`（部门不存在）；`401 UNAUTHENTICATED`。

### 3.4 `PUT /api/departments/{department_id}` — 修改部门（管理员）

部分更新：省略的字段保留原值。

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `name` | 否 | string，去除空白后 1–50 字符；若提供则不可为空 | 新名称，大小写不敏感唯一 |
| `description` | 否 | string，去除空白后 ≤500 字符；若提供则须为字符串 | 新描述，空串允许 |

成功响应：`200`，更新后的 `Department` 对象。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 DUPLICATE_DEPARTMENT`；`422 VALIDATION_ERROR`。

---

## 4. 员工

**用户公开对象**（`User`，绝不包含密码哈希）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 用户 ID |
| `username` | string | 登录账号，2–32 位，仅字母/数字/`_`/`.`/`-`，大小写不敏感唯一 |
| `employee_no` | string | 工号，2–32 位，同样的字符集，大小写不敏感唯一 |
| `name` | string | 姓名，1–50 字符 |
| `role` | string | `admin` 或 `employee` |
| `department_id` | integer \| null | 所属部门；管理员可以为 `null`，普通员工必须有部门 |
| `department_name` | string \| null | 所属部门名称（联表得到） |
| `title` | string | 职位，≤60 字符，可为空串 |
| `email` | string | 邮箱，≤100 字符；非空时须形如 `x@y.z`，非空邮箱大小写不敏感唯一 |
| `phone` | string | 联系电话，≤30 字符；只允许数字、`+`、`-`、空格、圆括号 |
| `is_active` | boolean | 是否启用 |
| `last_login_at` | string \| null | 最近登录时间（UTC） |
| `created_at` | string | 创建时间（UTC） |
| `updated_at` | string | 更新时间（UTC） |

### 4.1 `GET /api/users` — 员工列表（登录）

查询参数：

| 参数 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `department_id` | 否 | 整数 | 按所属部门过滤 |
| `role` | 否 | `admin` / `employee` | 按角色过滤；**其他值会被静默忽略，不报错** |
| `is_active` | 否 | `0` / `1` | 按启用状态过滤；其他值返回 `422 VALIDATION_ERROR` |
| `keyword` | 否 | string | 在姓名、登录账号、工号、邮箱中做模糊匹配（支持 `%`/`_` 转义） |
| `include_inactive` | 否 | 查询布尔值 | 仅对管理员生效；为真时管理员可看到停用账号 |

过滤优先级：普通员工始终被强制为 `is_active=1`，`include_inactive` 无效；管理员若传 `is_active` 则按该值过滤，否则默认只返回启用账号，`include_inactive` 为真时返回启用与停用账号。结果按启用状态降序、管理员优先、工号升序排序，无分页。

成功响应：`{ "items": User[] }`。主要错误：`422 VALIDATION_ERROR`（`is_active` 非法、`department_id` 非整数）；`401 UNAUTHENTICATED`。

### 4.2 `POST /api/users` — 创建员工账号（管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `username` | 是 | string，2–32 位，`^[A-Za-z0-9_.-]{2,32}$` | 登录账号，唯一 |
| `password` | 是 | string，8–64 位，至少含一个字母和一个数字 | 初始密码 |
| `name` | 是 | string，去除空白后 1–50 字符 | 姓名 |
| `employee_no` | 是 | string，2–32 位，`^[A-Za-z0-9_.-]{2,32}$` | 工号，唯一 |
| `role` | 否 | `admin` / `employee`，默认 `employee` | 角色 |
| `department_id` | 视角色 | 正整数 | `employee` 必填且对应部门必须存在；`admin` 可省略/为 `null`，若提供则部门必须存在 |
| `title` | 否 | string，≤60 字符 | 默认空串 |
| `email` | 否 | string，≤100 字符；非空时须符合邮箱正则 | 默认空串 |
| `phone` | 否 | string，≤30 字符；须匹配 `^[0-9+\-\s()]{0,30}$` | 默认空串 |

成功响应：`201`，新建的 `User` 对象（启用状态，工号/账号等唯一约束）。

主要错误：`403 FORBIDDEN`；`409 DUPLICATE_USERNAME` / `DUPLICATE_EMPLOYEE_NO` / `DUPLICATE_EMAIL`；`422 VALIDATION_ERROR`。

### 4.3 `PUT /api/users/{user_id}` — 修改员工资料（管理员）

路径参数：`user_id`。**该接口不是严格的全量替换，也不是普通的部分更新**，实际规则如下：

| 字段 | 必填 | 类型 / 约束 | 实际行为 |
|---|---|---|---|
| `name` | **是** | string，1–50 字符 | 每次都必须提交；空值报 422 |
| `employee_no` | 否 | string，2–32 位，同样的工号字符集 | 省略、空串或 `null` 时**保留原工号**；提供时校验唯一 |
| `title` | 否 | string，≤60 字符 | 省略或 `null` 时按空串处理，**原值会被清空** |
| `email` | 否 | string，≤100 字符，邮箱格式校验 | 省略或 `null` 时按空串处理，**原值会被清空** |
| `phone` | 否 | string，≤30 字符，电话格式校验 | 省略或 `null` 时按空串处理，**原值会被清空** |
| `department_id` | 否 | 整数；`null` 可表示无部门 | 完全省略时保留原部门；提供则校验存在；普通员工清空部门会报 422 |
| `username` / `role` / `password` / `is_active` | — | — | 本接口**不修改**这些字段，随请求提交也会被忽略 |

成功响应：`200`，更新后的 `User` 对象。角色不可在此接口修改；启用状态用 4.4，密码用 4.5。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 DUPLICATE_EMPLOYEE_NO` / `DUPLICATE_EMAIL`；`422 VALIDATION_ERROR`。

### 4.4 `PATCH /api/users/{user_id}/status` — 启用/停用账号（管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `is_active` | 实际必填 | boolean 或 `0` / `1` | 目标状态；**省略时按 `false` 处理，即会停用账号**；`null` 或字符串会报 422 |

成功响应：`200`，更新后的 `User` 对象。

- 停用会立即删除目标用户的全部登录会话；启用不会自动创建会话。
- 管理员不能停用自己（`409 CANNOT_DISABLE_SELF`）；停用管理员时若会导致系统没有其他启用管理员，返回 `409 LAST_ADMIN`。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 CANNOT_DISABLE_SELF` / `LAST_ADMIN`；`422 VALIDATION_ERROR`。

### 4.5 `POST /api/users/{user_id}/reset-password` — 管理员重置密码（管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `new_password` | 是 | string，8–64 位，至少含一个字母和一个数字 | 新密码 |

成功响应：`{ "ok": true, "message": "密码已重置，该账号的现有登录会话已失效" }`。重置后该用户全部会话失效（包括管理员重置自己时自己的当前令牌）。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`422 VALIDATION_ERROR`。

---

## 5. 会议室

**会议室对象**（`Room`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 会议室 ID |
| `name` | string | 名称，1–60 字符，大小写不敏感唯一 |
| `location` | string | 位置，1–120 字符 |
| `capacity` | integer | 容纳人数，1–10000 |
| `description` | string | 描述，≤500 字符，可为空串 |
| `is_active` | boolean | 是否启用 |
| `created_at` | string | 创建时间（UTC） |
| `updated_at` | string | 更新时间（UTC） |

### 5.1 `GET /api/rooms/availability` — 按时间段查询会议室可用性（登录）

查询参数：

| 参数 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `start_time` | 是 | 本地/带时区 ISO 时间 | 查询开始时间；缺失或非法报 422 |
| `end_time` | 是 | 本地/带时区 ISO 时间 | 必须晚于 `start_time` |
| `exclude_meeting_id` | 否 | 整数 | 编辑会议时排除该会议自身占用；若该会议存在，其所在的停用会议室也会保留在结果中 |

成功响应：`{ "items": AvailabilityRoom[] }`，按启用状态降序、`id` 升序。每个元素包含 `Room` 的全部字段，另加：

| 字段 | 类型 | 说明 |
|---|---|---|
| `available` | boolean | 该时间段内没有其他有效会议占用即为 `true` |
| `conflict` | object \| null | 无冲突为 `null`；有冲突时为最早冲突会议的信息。可见会议（管理员、组织者、受邀人）返回 `{ id, title, start_time, end_time }`；对不可见会议仅返回 `{ start_time, end_time, restricted: true }`（不含标题、组织者与 ID） |

- 只统计 `status='scheduled'` 的会议；判定为半开区间相交：`existing.start_time < end_time AND existing.end_time > start_time`，首尾相接不算冲突。
- 冲突会议的可见性口径与会议详情一致：管理员、该会议组织者与受邀人可见完整标题；其他普通员工只能看到占用时段，`restricted` 为 `true`。
- 默认不返回停用会议室；仅当 `exclude_meeting_id` 指向的会议正在使用某停用会议室时，该停用会议室才作为候选项返回。
- 不校验查询时段是否在过去，也不按人数筛选；是否可用只由时间冲突决定。

主要错误：`422 VALIDATION_ERROR`（缺少时间、时间格式错误、`end_time <= start_time`、`exclude_meeting_id` 非整数）；`401 UNAUTHENTICATED`。

### 5.2 `GET /api/rooms` — 会议室列表（登录）

查询参数：

| 参数 | 必填 | 类型 | 说明 |
|---|---|---|---|
| `include_inactive` | 否 | 查询布尔值 | 仅管理员生效；为真时包含停用会议室。普通员工传入也会被忽略，始终只返回启用会议室 |

成功响应：`{ "items": RoomWithCounts[] }`，按启用状态降序、`id` 升序。每个元素为 `Room` 全部字段，另加：

| 字段 | 类型 | 说明 |
|---|---|---|
| `upcoming_count` | integer | `status='scheduled'` 且 `end_time > now` 的会议数；**包含当前进行中的会议** |
| `ongoing_count` | integer | `status='scheduled'` 且 `start_time <= now < end_time` 的会议数（是上一项的子集） |

主要错误：`401 UNAUTHENTICATED`。

### 5.3 `POST /api/rooms` — 新增会议室（管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `name` | 是 | string，1–60 字符 | 名称，唯一 |
| `location` | 是 | string，1–120 字符 | 位置 |
| `capacity` | 是 | 整数，1–10000 | 容纳人数 |
| `description` | 否 | string，≤500 字符 | 默认空串 |
| `is_active` | 否 | boolean 或 `0`/`1`，默认 `true` | 是否启用 |

成功响应：`201`，新建的 `Room` 对象。

主要错误：`403 FORBIDDEN`；`409 DUPLICATE_ROOM`；`422 VALIDATION_ERROR`。

### 5.4 `PUT /api/rooms/{room_id}` — 修改会议室（管理员）

路径参数：`room_id`。部分更新，省略的字段保留原值。可提交字段为 `name`、`location`、`capacity`、`description`、`is_active`，约束同 5.3；其中 `capacity` 若省略/为 `null`/空串则保留原值；`is_active` 省略保留原值。

成功响应：`200`，更新后的 `Room` 对象。

> 实现注意：更新时若显式提交空字符串 `name` 或 `location`，会被数据库 `CHECK` 约束拒绝，并被统一异常分支映射为 `409 DUPLICATE_ROOM`，而不是 422（见 §15）。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 DUPLICATE_ROOM`；`422 VALIDATION_ERROR`。

### 5.5 `GET /api/rooms/{room_id}/schedule` — 会议室日程（登录）

路径参数：`room_id`。查询参数：

| 参数 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `from` | 否 | `YYYY-MM-DD` | 起始日期，默认服务器当天（北京时间） |
| `to` | 否 | `YYYY-MM-DD` | 结束日期，默认 `from + 7 天`；含首尾日期，默认共 8 个自然日；`to < from` 或相差超过 366 天报 422 |

成功响应：

```json
{
  "room": { "id": 1, "name": "星海会议室", "location": "A 座 5 层 · 501", "capacity": 12, "description": "…", "is_active": true, "created_at": "…Z", "updated_at": "…Z" },
  "range": { "from": "2026-09-16", "to": "2026-09-23" },
  "items": [
    {
      "id": 5,
      "title": "客户端性能优化专题会",
      "start_time": "2026-09-18T15:00:00",
      "end_time": "2026-09-18T16:00:00",
      "status": "scheduled",
      "organizer_name": "张伟",
      "state": "upcoming",
      "restricted": false
    }
  ]
}
```

- `items` 只包含 `status='scheduled'` 且与查询日期区间有重叠的会议（`start_time < to 次日 00:00` 且 `end_time > from 00:00`），按开始时间、ID 排序；不返回已取消会议。
- `state` 为按当前时间派生的 `upcoming/ongoing/ended`；`status` 固定为 `scheduled`。
- **未授权会议脱敏**：管理员、会议组织者、受邀人可见完整 `title` 与 `organizer_name`（`restricted=false`）；其他普通员工查询时，该类会议仍保留占用时段（`start_time/end_time/state`），但 `title` 返回“内部会议”、`organizer_name` 返回“其他员工”，并标记 `restricted=true`。
- 停用会议室：管理员仍可查看；普通员工返回 `404 NOT_FOUND`。

主要错误：`404 NOT_FOUND`；`422 VALIDATION_ERROR`；`401 UNAUTHENTICATED`。

---

## 6. 会议

### 6.1 会议摘要对象（列表项 / 看板会议条目）

会议列表项、看板 `next_meetings` 与 `pending_invitations` 使用同一摘要结构：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 会议 ID |
| `title` | string | 主题，1–120 字符 |
| `start_time` / `end_time` | string | 会议起止时间（北京时间，本地时间字符串） |
| `room_id` | integer | 会议室 ID |
| `organizer_id` | integer | 组织者用户 ID |
| `status` | string | 持久化状态：`scheduled`（有效）或 `cancelled`（已取消） |
| `created_at` / `updated_at` | string | 创建/更新时间（UTC） |
| `cancelled_at` | string \| null | 取消时间（UTC）；未取消为 `null` |
| `room_name` / `room_location` / `room_capacity` | string / string / integer | 会议室名称、位置、容量 |
| `organizer_name` / `organizer_username` | string | 组织者姓名、登录账号 |
| `organizer_department_id` | integer \| null | 组织者部门 ID |
| `organizer_department` | string \| null | 组织者部门名称 |
| `invitee_count` | integer | 参会名单总人数（含所有邀请状态，不含组织者默认加入） |
| `pending_count` / `accepted_count` / `declined_count` | integer | 各邀请状态人数 |
| `checked_in_count` | integer | 该会议 `attendances` 记录数 |
| `has_minutes` | boolean | 是否已有会议纪要 |
| `state` | string | 派生展示状态：`upcoming` / `ongoing` / `ended` / `cancelled` |
| `check_in_open_at` | string | 签到开放时间（本地），恒为 `start_time - 30 分钟` |
| `check_in_window_open` | boolean | 当前是否处于签到时间窗（`status='scheduled'` 且 `check_in_open_at <= now < end_time`）；不考虑是否接受邀请 |
| `can_check_in` | boolean | 当前用户现在是否可签到（见下方公式） |
| `my_invitation_status` | string \| null | 当前用户的邀请状态 `pending` / `accepted` / `declined`；未受邀为 `null` |
| `my_checked_in_at` | string \| null | 当前用户的签到时间（UTC）；未签到为 `null` |
| `my_relation` | string | 当前用户与会议的关系：`organizer`（优先）> `participant` > `admin` |

- `can_check_in = my_invitation_status == "accepted" && status == "scheduled" && my_checked_in_at == null && check_in_window_open`。
- `my_relation` 为 `admin` 表示当前用户是既非组织者也非参会人的管理员；管理员若受邀，仍可显示为 `participant`；组织者优先显示为 `organizer`。

### 6.2 `GET /api/meetings` — 会议列表（登录）

可见范围：管理员可查看全部会议；普通员工仅能查看**自己组织**或**存在本人参会记录（含已拒绝）**的会议。无权查看的会议不会出现在列表、详情、纪要和通知访问中。

查询参数：

| 参数 | 必填 | 类型 / 约束 / 默认 | 说明 |
|---|---|---|---|
| `scope` | 否 | `all` / `organized` / `participated` / `history`，默认 `all` | `organized`：我组织的；`participated`：我受邀的（不含仅组织）；`history`：已取消或已结束；`all`：全部可见。其他值报 422 |
| `state` | 否 | `upcoming` / `ongoing` / `ended` / `cancelled` / `all` | 按派生状态筛选；空或 `all` 不筛选；其他值报 422 |
| `keyword` | 否 | string | 模糊匹配主题、会议内容、议程、会议室名称、组织者姓名；去除首尾空白 |
| `room_id` | 否 | 整数 | 按会议室筛选 |
| `department_id` | 否 | 整数 | 按**组织者所属部门**筛选，不是参会人部门 |
| `from` | 否 | `YYYY-MM-DD` | 会议开始日期不早于该日 00:00 |
| `to` | 否 | `YYYY-MM-DD` | 会议开始日期不晚于该日 23:59:59；若同时提供 `from`，要求 `from <= to` |
| `page` | 否 | 整数，默认 1；下限 1 | 页码 |
| `page_size` | 否 | 整数，默认 8；范围收敛到 1–50 | 每页条数 |

排序：未结束的有效会议（`status='scheduled'` 且 `end_time > now`）在前，按开始时间升序；其余在后，按开始时间降序、ID 降序。

成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `items` | array | 会议摘要对象数组（结构见 6.1） |
| `total` | integer | 符合筛选条件的总数 |
| `page` | integer | 当前页码 |
| `page_size` | integer | 当前页大小 |
| `total_pages` | integer | 总页数；无数据时为 0 |
| `server_now` | string | 服务器当前北京时间 |

主要错误：`422 VALIDATION_ERROR`（`scope` / `state` 非法、日期/整数非法、`from > to`）；`401 UNAUTHENTICATED`。越界 `page`/`page_size` 会被收敛而不是报错。

### 6.3 `POST /api/meetings` — 创建会议（登录，任意用户可发起）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `title` | 是 | string，去除空白后 1–120 字符 | 会议主题 |
| `start_time` | 是 | ISO 时间 | 开始时间；规范化到北京时间秒级；支持本地/带时区输入 |
| `end_time` | 是 | ISO 时间 | 必须晚于 `start_time` |
| `room_id` | 是 | 正整数 | 会议室必须存在且 `is_active=true` |
| `content` | 否 | string，≤10000 字符 | 会议内容，默认空串 |
| `agenda` | 否 | string，≤10000 字符 | 会议议程，默认空串 |
| `invitee_ids` | 否 | 正整数数组，≤500 项，去重 | 指定受邀用户 ID；每个用户必须存在且启用 |
| `department_ids` | 否 | 正整数数组，≤500 项，去重 | 邀请部门；展开为所选部门当前**全部启用账号**（不区分角色，含启用管理员；停用账号除外），所选部门必须存在 |

- 组织者自动取当前登录用户，**不会自动成为参会人**；如需签到，须把本人加入邀请名单并由本人接受邀请。邀请名单可为空。
- 最终受邀人 = `invitee_ids` 与各所选部门启用成员的并集，按首次出现顺序去重；重复用户不会重复插入或重复通知。
- 新会议 `status='scheduled'`，创建时生成服务器唯一的 8 位签到码（字符集去掉了 `I/O/0/1`）；所有新受邀人邀请状态为 `pending`、`responded_at=null`、`invited_at` 为当前 UTC 时间；同时为每位受邀人创建 `invitation` 通知。
- 会议室必须启用；服务层检查与数据库触发器都会拒绝同会议室有效会议的重叠，首尾相接不算冲突。**时间不要求在未来**。
- 成功响应：`201`，返回会议详情（结构见 6.4）；组织者和管理员此时可见 `check_in_code`。

主要错误：`422 VALIDATION_ERROR`（字段校验、时间顺序、所选会议室不存在/停用、所选部门不存在、参会人不存在/停用）；`409 ROOM_CONFLICT`（`error.details` 为冲突会议的 `{id,title,start_time,end_time}`）；`403`/`401` 对应鉴权异常。

### 6.4 `GET /api/meetings/{meeting_id}` — 会议详情（管理员 / 组织者 / 参会人）

访问权限：管理员可查看任意会议；普通员工仅可查看自己组织或作为参会人（含已拒绝）的会议。其他登录用户返回 `403 FORBIDDEN`。

成功响应在 6.1 的全部字段基础上增加：

| 字段 | 类型 | 说明 |
|---|---|---|
| `content` / `agenda` | string | 会议内容 / 议程 |
| `check_in_code` | string \| null | 8 位签到码。仅当当前用户为**组织者或管理员**且会议 `status='scheduled'` 时返回字符串，否则为 `null`。已结束但未取消的有效会议对组织者/管理员仍可见；已取消会议对所有人为 `null` |
| `cancelled_by_name` | string \| null | 取消人姓名；未取消为 `null`（不返回内部 `cancelled_by` 字段） |
| `organizer_title` / `organizer_email` / `organizer_employee_no` | string | 组织者职位、邮箱、工号 |
| `organizer_is_active` | boolean | 组织者账号是否启用 |
| `room_description` | string | 会议室描述 |
| `room_is_active` | boolean | 会议室当前是否启用 |
| `participants` | array | 参会人详情数组（见下表），按 `invited_at`、`user_id` 排序 |
| `my_invitation_status` / `my_checked_in_at` / `my_relation` | — | 同 6.1 |
| `permissions` | object | 当前用户的操作权限布尔集合，见下表 |
| `check_in_window` | object | `{ opens_at, closes_at, state, is_open }`（见下） |
| `minutes` | object \| null | 有纪要时为纪要对象（见 §9），否则为 `null`；所有有会议访问权的人都可看到 |
| `server_now` | string | 服务器当前北京时间 |

`participants[]` 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `user_id` | integer | 受邀用户 ID |
| `invitation_status` | string | `pending` / `accepted` / `declined` |
| `invited_at` | string | 邀请时间（UTC） |
| `responded_at` | string \| null | 回复时间（UTC）；`pending` 时必为 `null` |
| `name` / `username` / `employee_no` / `role` / `title` / `email` / `phone` | — | 受邀用户资料 |
| `is_active` | boolean | 受邀用户当前是否启用（历史受邀后停用仍保留在名单中） |
| `department_id` / `department_name` | integer \| null / string \| null | 受邀用户部门 |
| `check_in_at` | string \| null | 签到时间（UTC）。**仅组织者或管理员**的响应包含此键；普通参会人响应中该键被直接移除，不是 `null` |
| `checked_in` | boolean | 是否已签到；所有有权限查看详情的人都可见 |

`permissions` 字段（全部为 boolean）：

| 字段 | 为 `true` 的条件 |
|---|---|
| `can_edit` | `(当前用户是管理员或组织者) && status == 'scheduled'` |
| `can_cancel` | 同上（取消必须 `status == 'scheduled'`） |
| `can_manage_participants` | 同上（可追加/移除参会人的展示权限） |
| `can_edit_minutes` | **当前用户是组织者本人**（管理员非组织者不行）且 `status == 'scheduled'` 且 `state == 'ended'` |
| `can_respond` | 当前用户在参会名单中、`status == 'scheduled'`、`now < end_time`、本人尚未签到；不要求当前仍为 `pending` |
| `can_check_in` | 当前用户的邀请状态为 `accepted`、`status == 'scheduled'`、本人尚未签到、`check_in_window.state == 'open'` |

`check_in_window` 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `opens_at` | string | 签到开放时间（本地），恒为 `start_time - 30 分钟` |
| `closes_at` | string | 签到关闭时间（本地），等于 `end_time` |
| `state` | string | 已取消恒为 `closed`；有效会议按 `now < opens_at → not_open`、`opens_at <= now < end_time → open`、`now >= end_time → closed` |
| `is_open` | boolean | 等价于 `state == "open"` |

签到窗口为半开区间 `[start_time - 30 分钟, end_time)`：开始前 30 分钟整即可签到，结束时刻整点已关闭。

主要错误：`404 NOT_FOUND`（会议不存在）；`403 FORBIDDEN`（无访问权）；`401 UNAUTHENTICATED`。

### 6.5 `PUT /api/meetings/{meeting_id}` — 修改会议（仅组织者/管理员）

权限：组织者本人或任意管理员；其他用户 `403 FORBIDDEN`；会议不存在 `404 NOT_FOUND`；已取消会议 `409 MEETING_CANCELLED`。本接口为局部更新，省略字段保留原值；**未限制会议是否已结束**。

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `title` | 否（若提交则必填） | string，去除空白后 1–120 字符 | 省略保留；显式提交空值报 422 |
| `content` | 否 | string，≤10000 字符 | 省略保留；`null` 按空串处理 |
| `agenda` | 否 | string，≤10000 字符 | 省略保留；`null` 按空串处理 |
| `start_time` | 否 | ISO 时间 | 省略保留；规范化后与 `end_time` 比较，`end_time` 必须更晚 |
| `end_time` | 否 | ISO 时间 | 省略保留 |
| `room_id` | 否 | 正整数 | 省略保留；若更换会议室则新会议室必须启用；若不更换，允许保留原停用会议室 |
| `invitee_ids` | 否 | 正整数数组，≤500 项，去重 | 见下方参会人更新语义 |
| `department_ids` | 否 | 正整数数组，≤500 项，去重 | 邀请部门；展开为所选部门当前全部启用账号 |

参会人更新语义（**重要，字段名与追加接口不同**）：

- 两个字段都省略：参会名单不变。
- 只提交 `invitee_ids`：最终名单 = 该数组（可传 `[]` 清空）；未在数组中的原参会人被移除。
- 只提交 `department_ids`：最终名单 = **原有全部参会人** ∪ 所选部门当前启用账号（只增不减）。
- 同时提交两者：最终名单 = `invitee_ids` ∪ 所选部门当前启用账号（以显式数组为基线，原参会人中不在该结果的被移除）。
- 新增人员必须存在且启用；**已在名单中的停用人员可以保留**（在其他编辑场景下，新邀请停用账号会被拒绝）。新增人员为 `pending` 并收到 `invitation` 通知；被移除人员不发送通知，且其签到记录随参会记录一起删除。
- 会议主题/内容/议程/参会名单的纯文本或名单变更**不会**重置已有邀请确认和签到（仅新增者待确认、被移除者消失）。

时间或会议室变更的重置规则：

- 触发条件：规范化后的 `start_time`、`end_time` 或 `room_id` 相对原值发生变化。
- 同一事务内：更新会议 → 删除该会议**全部** `attendances` 签到记录 → 将所有当前参会人（含新增者）重置为 `pending`、`responded_at=null` → 给保留下来的原有参会人发送 `meeting_updated` 通知。新增人员已在上一步收到 `invitation`，不会重复收到变更通知。
- 签到码在修改会议时保持不变。
- 结束后仍可修改或取消；见 §13 / §15 的说明。

成功响应：`200`，修改后的会议详情（6.4 的完整结构，含 `permissions`、`participants` 等）。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED`；`409 ROOM_CONFLICT`；`422 VALIDATION_ERROR`。

### 6.6 `POST /api/meetings/{meeting_id}/cancel` — 取消会议（仅组织者/管理员）

无请求体字段。权限：组织者本人或管理员；已取消会议返回 `409 MEETING_CANCELLED`；不存在 `404`。

- 将 `status` 置为 `cancelled`，记录 `cancelled_at`、`cancelled_by`，更新 `updated_at`；向当前全部参会人发送 `meeting_cancelled` 通知。
- 保留会议、参会记录、已存在的签到记录和纪要；不删除历史数据。
- 由于会议室冲突只检查 `status='scheduled'` 的会议，取消后该会议室同一时间可立即重新预约（会议室被释放）。
- 取消不可恢复（数据库触发器禁止从 `cancelled` 改回 `scheduled`）；重复取消报 409。取消后不能再编辑会议、回复邀请、签到、追加/移除参会人或写纪要。
- **不限制会议是否已结束**：任何 `scheduled` 会议都可取消，包括已结束的会议。

成功响应：`200`，取消后的会议详情（`state="cancelled"`、`status="cancelled"`、`check_in_code=null`、`permissions` 中会议管理类权限均为 `false`）。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED`。

---

## 7. 参会人员与邀请回复

### 7.1 `POST /api/meetings/{meeting_id}/respond` — 回复/修改参会邀请（仅受邀参会人）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `status` | 是 | `accepted` 或 `declined` | 回复结果；其他值报 422 |

规则：

- 仅当前用户在该会议 `meeting_participants` 中有记录时可调用；非受邀者（包括未被邀请的组织者）返回 `403 FORBIDDEN`。
- 已取消会议报 `409 MEETING_CANCELLED`；`now >= end_time` 报 `409 MEETING_ENDED`；已有签到记录时报 `409 ALREADY_CHECKED_IN`。
- 在会议结束前且未签到时，可以在 `accepted` 与 `declined` 之间改答，不要求当前状态为 `pending`。`pending` 时 `responded_at` 为 `null`；变为 `accepted/declined` 时 `responded_at` 记录当前 UTC 时间。
- `status` 与当前状态相同时为幂等操作：不修改邀请记录、不刷新 `responded_at`，仍返回 `200` 详情。
- 不发送通知。

成功响应：`200`，会议详情（6.4 的完整结构）。`my_invitation_status` 为最新状态，`participants[].responded_at` 同步更新。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED` / `MEETING_ENDED` / `ALREADY_CHECKED_IN`；`422 VALIDATION_ERROR`。

### 7.2 `POST /api/meetings/{meeting_id}/participants` — 追加参会人员（仅组织者/管理员）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `user_ids` | 否（与 `department_ids` 至少填一项） | 正整数数组，≤500 项，去重 | 要追加的用户 ID；不存在或停用会被拒绝 |
| `department_ids` | 否（与 `user_ids` 至少填一项） | 正整数数组，≤500 项，去重 | 要追加的部门；展开为当前全部启用账号 |

- **字段名是 `user_ids`，不是创建/修改会议时的 `invitee_ids`**。
- 只追加、不替换：已在名单中的人保持原邀请状态；不存在的新增者不存在，重复者忽略；新增者为 `pending`、`responded_at=null`，并收到 `invitation` 通知；只有确实新增了人员才更新会议 `updated_at`。
- 已取消会议 `409 MEETING_CANCELLED`；已结束但未取消的会议仍可调用（服务层未加结束时间限制）。
- 成功响应：`200`，会议详情。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED`；`422 VALIDATION_ERROR`（两者都空、账号/部门不存在、停用账号等）。

### 7.3 `DELETE /api/meetings/{meeting_id}/participants/{user_id}` — 移除参会人员（仅组织者/管理员）

无请求体、无查询参数。路径参数：`meeting_id`、`user_id`。

- 删除 `meeting_participants` 中该记录；该员工的签到记录会被复合外键 `ON DELETE CASCADE` **一并删除**（即使其已签到）；不发送通知。
- 若该员工不在本场会议参会名单中，返回 `404 NOT_FOUND`；已取消会议返回 `409 MEETING_CANCELLED`；已结束但未取消的会议仍可移除。
- 不检查该记录是否为组织者；若组织者把自己加入过名单，也可被移除。
- 成功响应：`200`，移除后的会议详情。

主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED`。

---

## 8. 签到

### 8.1 `POST /api/check-ins` — 输入签到码签到（登录，须为已接受邀请的参会人）

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `code` | 是 | string | 签到码；服务端先做归一化：转大写并只保留字母与数字（忽略空格、连字符等），空结果报 422。不区分大小写 |

- 请求体**不包含** `meeting_id`；签到码全系统唯一，服务端按归一化后的码定位会议。签到码由会议创建时生成，在会议详情中对组织者/管理员可见。
- 成功响应（`200`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `ok` | boolean | `true` |
| `message` | string | 成功提示，包含会议主题 |
| `meeting_id` | integer | 会议 ID |
| `meeting_title` | string | 会议主题 |
| `check_in_at` | string | 实际签到时间（UTC） |

- 校验顺序：归一化非空 → 查码（无则 `400 CHECK_IN_CODE_INVALID`）→ 会议未取消 → 当前用户在名单中 → 邀请状态为 `accepted` → 未重复签到 → 当前时间在窗口内。
- 签到窗口为 `[start_time - 30 分钟, end_time)`；`now < opens_at` 返回 `409 CHECK_IN_NOT_OPEN`（`details.opens_at` 为本地时间）；`now >= end_time` 返回 `409 CHECK_IN_CLOSED`（`details.closes_at` 为本地时间）。
- 只有当前登录用户本人签到；组织者不会自动获得签到资格，须本人也在名单中且已接受邀请。管理员同样须受邀并接受后才能签到。
- 每个用户每场会议最多一条 `attendances` 记录；重复请求返回 `409 ALREADY_CHECKED_IN`，`details.check_in_at` 为首次签到时间。

主要错误：`422 VALIDATION_ERROR`（缺少/空签到码）；`400 CHECK_IN_CODE_INVALID`；`403 NOT_INVITED` / `NOT_ACCEPTED`；`409 MEETING_CANCELLED` / `ALREADY_CHECKED_IN` / `CHECK_IN_NOT_OPEN` / `CHECK_IN_CLOSED`；`401`。

---

## 9. 会议纪要

**纪要对象**（`Minutes`，`GET /minutes`、`PUT /minutes` 以及会议详情中的 `minutes` 均为此结构）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `meeting_id` | integer | 会议 ID（一对一） |
| `content` | string | 会议内容，1–20000 字符 |
| `discussion` | string | 讨论事项，≤20000 字符，可为空串 |
| `conclusions` | string | 会议结论，≤20000 字符，可为空串 |
| `created_by` | integer | 首次创建纪要的用户 ID（当前实现即组织者 ID） |
| `created_at` | string | 首次创建时间（UTC） |
| `updated_at` | string | 最近保存时间（UTC） |
| `created_by_name` | string | 创建人姓名 |
| `action_items` | array | 待办事项数组，按 `position`、`id` 排序 |

`action_items[]` 字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 待办事项 ID |
| `content` | string | 待办内容，1–500 字符 |
| `owner_id` | integer | 责任人用户 ID |
| `position` | integer | 排序位置，从 0 开始，保存时按提交顺序重排 |
| `created_at` | string | 本次保存的创建时间（UTC） |
| `owner_name` / `owner_title` | string | 责任人姓名、职位 |
| `owner_department` | string \| null | 责任人部门名称 |
| `owner_is_active` | boolean | 责任人账号当前是否启用 |

### 9.1 `GET /api/meetings/{meeting_id}/minutes` — 查看会议纪要（管理员 / 组织者 / 参会人）

- 访问权限：管理员、会议组织者、存在 `meeting_participants` 记录的人员（含已拒绝）；其他用户 `403 FORBIDDEN`。
- 成功响应：`200`，直接返回 `Minutes` 对象（**不是** `{ "minutes": ... }` 包装）。
- 未创建纪要时返回 `404 NOT_FOUND`，消息为“该会议尚未创建会议纪要”。会议取消后已有纪要仍可查看。
- 主要错误：`404 NOT_FOUND`；`403 FORBIDDEN`；`401 UNAUTHENTICATED`。

### 9.2 `PUT /api/meetings/{meeting_id}/minutes` — 创建/更新会议纪要（仅会议组织者）

权限：**只允许 `meeting_id` 的组织者本人**。管理员不是组织者时同样返回 `403 FORBIDDEN`；普通参会人也不可写。已取消会议返回 `409 MEETING_CANCELLED`；仅当 `now >= end_time` 且会议有效时才允许创建/修改，否则 `409 MEETING_NOT_ENDED`。

请求体字段：

| 字段 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `content` | 是 | string，去除空白后 1–20000 字符 | 会议内容 |
| `discussion` | 否 | string，≤20000 字符 | 讨论事项，默认空串 |
| `conclusions` | 否 | string，≤20000 字符 | 会议结论，默认空串 |
| `action_items` | 否 | 数组，最多 50 条；默认 `[]` | 待办事项；每次保存整体替换原有待办 |
| `action_items[].content` | 是 | string，去除空白后 1–500 字符 | 待办内容 |
| `action_items[].owner_id` | 是 | 正整数 | 责任人用户 ID；用户必须存在（可为停用账号，不要求是参会人） |

- 首次保存插入纪要；再次保存更新 `content/discussion/conclusions/updated_at`，保留原 `created_by` 与 `created_at`；待办事项全部删除后按提交顺序重建（`position` 为 0、1、…），所有待办的 `created_at` 更新为本次保存时间。
- 成功响应：`200`，保存后的 `Minutes` 对象（与 GET 相同）。
- 主要错误：`403 FORBIDDEN`；`404 NOT_FOUND`；`409 MEETING_CANCELLED` / `MEETING_NOT_ENDED`；`422 VALIDATION_ERROR`。

---

## 10. 通知

**通知对象**（`Notification`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | integer | 通知 ID |
| `type` | string | `invitation`（邀请）、`meeting_updated`（时间/会议室变更）、`meeting_cancelled`（取消） |
| `title` / `body` | string | 通知标题、正文 |
| `meeting_id` | integer \| null | 关联会议 ID；会议删除后可能为 `null`（当前无删除接口） |
| `created_at` | string | 创建时间（UTC） |
| `read_at` | string \| null | 已读时间（UTC）；未读为 `null` |
| `meeting_title` | string \| null | 关联会议主题（联表） |
| `meeting_status` | string \| null | `scheduled` / `cancelled`（联表） |
| `is_read` | boolean | 等价于 `read_at != null` |

### 10.1 `GET /api/notifications` — 当前用户通知列表（登录）

查询参数：`unread_only`（否，查询布尔值）——为真时只返回未读通知。

成功响应：`{ "items": Notification[], "unread_count": integer }`。仅返回当前用户自己的通知，按 `created_at` 降序、`id` 降序，**固定最多 100 条**（无 `limit`/分页参数）；`unread_count` 始终是当前用户全部未读总数，不受 `unread_only` 与 100 条上限影响。

主要错误：`401 UNAUTHENTICATED`。

### 10.2 `POST /api/notifications/read-all` — 全部标记已读（登录）

无请求体。仅将当前用户自己的未读通知写入 `read_at`，不影响其他用户。成功响应：`{ "ok": true, "unread_count": 0 }`。

### 10.3 `POST /api/notifications/{notification_id}/read` — 单条标记已读（登录）

路径参数：`notification_id`。无请求体。仅通知接收人可操作；通知不存在或不属于当前用户时统一返回 `404 NOT_FOUND`（不泄露他人通知是否存在）。已读时重复调用为幂等操作。成功响应：`{ "ok": true, "unread_count": integer }`（当前用户最新未读总数）。

---

## 11. 工作台与统计

### 11.1 `GET /api/dashboard` — 工作台（登录）

无参数。成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `role` | string | 当前用户角色 |
| `server_now` | string | 服务器当前北京时间 |
| `summary` | object | 工作台指标，见下表 |
| `next_meetings` | array | 最多 5 条，当前用户可见的 `upcoming` / `ongoing` 有效会议摘要（结构见 6.1），按开始时间升序 |
| `pending_invitations` | array | 最多 5 条，当前用户受邀、仍 `pending`、会议有效且未结束的会议摘要（结构见 6.1） |
| `recent_notifications` | array | 最近最多 5 条当前用户通知（结构见 §10） |

`summary` 字段：

| 字段 | 类型 | 口径 |
|---|---|---|
| `upcoming_count` | integer | 管理员：全部 `scheduled` 且 `end_time > now` 的会议数；普通员工：自己可见的同类会议数。**包含进行中的会议** |
| `pending_invitation_count` | integer | 当前用户本人待确认的邀请数：`invitation_status='pending'`、会议 `scheduled` 且 `end_time > now` |
| `organized_count` | integer | 当前用户组织的 `scheduled` 会议数（包含进行中、已结束；不含已取消） |
| `unread_notifications` | integer | 当前用户未读通知数 |
| `today_meeting_count` | integer | **全系统**当天开始的 `scheduled` 会议数（按开始时间所在自然日，不按用户可见范围过滤） |
| `active_employee_count` | integer | **全系统**启用中的普通员工数（`role='employee' AND is_active=1`） |
| `active_room_count` | integer | **全系统**启用中的会议室数 |

`next_meetings` 与 `pending_invitations` 的条目复用列表摘要结构（含 `state`、`my_invitation_status`、`can_check_in` 等）。`next_meetings` 的实现先取会议列表（`scope=all`）第一页最多 50 条，再筛选 `upcoming/ongoing` 取前 5 条；`pending_invitations` 从 `scope=participated` 第一页最多 100 条中筛选后取前 5 条。

主要错误：`401 UNAUTHENTICATED`。

### 11.2 `GET /api/statistics/overview` — 全局统计概览（管理员）

查询参数：

| 参数 | 必填 | 类型 / 约束 | 说明 |
|---|---|---|---|
| `from` | 否 | `YYYY-MM-DD` | 按会议 `start_time` 所在日期过滤，包含该日 00:00 起 |
| `to` | 否 | `YYYY-MM-DD` | 包含该日至 23:59:59；若同时提供 `from`，必须 `from <= to` |

成功响应：

| 字段 | 类型 | 说明 |
|---|---|---|
| `scope` | string | 固定 `global`（全局口径） |
| `period` | object | `{ "from": 输入值或 null, "to": 输入值或 null }`，原样回显日期字符串 |
| `generated_at` | string | 统计生成时间（北京时间） |
| `summary` | object | `{ total_meetings, upcoming, ongoing, ended, cancelled }`：范围内全部会议按当前时间划分的状态数；`total_meetings` 为总数，其他四项之和等于总数 |
| `status_breakdown` | object | `{ upcoming, ongoing, ended, cancelled }`，与 `summary` 中对应四项一致 |
| `invitation` | object | `{ pending, accepted, declined, total, response_rate, acceptance_rate }` |
| `checkin` | object | `{ expected, checked_in, not_checked_in, rate }` |
| `department_stats` | array | 部门统计数组，字段见下表；包含所有部门（无会议也返回），按 `meeting_count` 降序、`department_id` 升序 |
| `room_stats` | array | 会议室统计数组，字段见下表；包含所有会议室（含停用），按 `room_id` 升序 |
| `total_booked_minutes` | integer | 所有会议室 `booked_minutes` 之和 |

`department_stats[]`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `department_id` / `department_name` | integer / string | 部门 |
| `employee_count` | integer | 该部门启用中的普通员工数（**只统计 `role='employee'`**，不含管理员；与 `/departments` 的 `employee_count` 口径不同） |
| `meeting_count` | integer | 会议组织者当前归属该部门、且状态为 `scheduled` 的范围内会议数（含进行中/已结束） |
| `cancelled_count` | integer | 同一口径下已取消会议数 |
| `ended_count` | integer | 同一口径下已结束的有效会议数 |

`room_stats[]`：

| 字段 | 类型 | 说明 |
|---|---|---|
| `room_id` / `room_name` / `room_location` / `capacity` | — | 会议室资料 |
| `meeting_count` | integer | 范围内、`status='scheduled'` 且使用该会议室的会议数 |
| `booked_minutes` | integer | 上述有效会议时长（分钟）之和，按起止时间计算并四舍五入为整数 |
| `checked_in_count` | integer | 上述会议关联的 `attendances` 记录数之和 |
| `accepted_count` | integer | 上述会议中 `invitation_status='accepted'` 的参会记录数 |
| `booking_share` | number | 该会议室 `booked_minutes / total_booked_minutes * 100`，保留 1 位小数；总时长为 0 时为 `0.0` |

统计口径：

- 日期范围筛选统一作用于 `meetings.start_time`：`from` 当日 00:00 起，`to` 次日 00:00 前；`summary`、邀请、签到、部门、会议室统计都受该范围限制。
- `invitation`：仅统计范围内 `status='scheduled'` 的会议（不含已取消）的**全部参会记录**。`total = pending + accepted + declined`；`response_rate = round((accepted + declined) / total * 100, 1)`；`acceptance_rate = round(accepted / total * 100, 1)`；无记录时为 `0.0`。
- `checkin`：仅统计范围内 `status='scheduled'` 且 `start_time <= now`（已开始：进行中或已结束）的会议，且仅以 `invitation_status='accepted'` 的参会记录作为应到人数：`expected` 为应到数；`checked_in` 为其中存在 `attendances` 记录的人数；`not_checked_in = max(expected - checked_in, 0)`；`rate = round(checked_in / expected * 100, 1)`（`expected=0` 时为 `0.0`）。已取消会议不进入邀请与签到统计。
- `department_stats.meeting_count` 只统计 `scheduled`；已取消单独进 `cancelled_count`。部门归属按“组织者当前所属部门”计算；组织者无部门/不存在时不计入任何部门，因此各部门 `meeting_count` 之和不一定等于 `summary.total_meetings`。
- `room_stats` 中，已取消会议不占用会议室，不计入 `meeting_count`、`booked_minutes`、`checked_in_count`、`accepted_count`；停用会议室也会出现在结果中。

主要错误：`403 FORBIDDEN`（非管理员）；`422 VALIDATION_ERROR`（日期格式非法或 `from > to`）；`401 UNAUTHENTICATED`。

---

## 12. 关键返回示例

> 示例值为便于说明的演示数据，字段名与类型与真实响应一致。会议时间均为北京时间本地时间，审计时间为 UTC。

### 12.1 登录

请求：

```http
POST /api/auth/login
Content-Type: application/json

{"username":"zhangwei","password":"Emp@123456"}
```

响应（`200`）：

```json
{
  "token": "ga3c0Y_ldx067A4UJ3ROjXjoOGknvDU2OBpWJo2He4X0Su0j",
  "token_type": "Bearer",
  "expires_at": "2026-12-21T13:24:00Z",
  "user": {
    "id": 2,
    "username": "zhangwei",
    "employee_no": "A0002",
    "name": "张伟",
    "role": "employee",
    "department_id": 1,
    "department_name": "产品研发部",
    "title": "后端工程师",
    "email": "zhangwei@huixu.example",
    "phone": "13800000002",
    "is_active": true,
    "last_login_at": "2026-12-20T13:24:00Z",
    "created_at": "2026-07-28T02:15:00Z",
    "updated_at": "2026-12-20T13:24:00Z"
  }
}
```

### 12.2 会议列表项

`GET /api/meetings?scope=all&page=1&page_size=8`（`zhangwei` 视角，仅展示 1 条）：

```json
{
  "items": [
    {
      "id": 1,
      "title": "第四季度项目复盘会",
      "start_time": "2026-09-16T09:55:00",
      "end_time": "2026-09-16T10:55:00",
      "room_id": 2,
      "organizer_id": 6,
      "status": "scheduled",
      "created_at": "2026-09-15T21:15:00Z",
      "updated_at": "2026-09-15T21:15:00Z",
      "cancelled_at": null,
      "room_name": "远航会议室",
      "room_location": "A 座 6 层 · 608",
      "room_capacity": 20,
      "organizer_name": "王芳",
      "organizer_username": "wangfang",
      "organizer_department_id": 2,
      "organizer_department": "市场运营部",
      "invitee_count": 5,
      "pending_count": 0,
      "accepted_count": 4,
      "declined_count": 1,
      "checked_in_count": 2,
      "has_minutes": false,
      "my_invitation_status": "accepted",
      "my_checked_in_at": null,
      "state": "ongoing",
      "check_in_open_at": "2026-09-16T09:25:00",
      "check_in_window_open": true,
      "can_check_in": true,
      "my_relation": "participant"
    }
  ],
  "total": 10,
  "page": 1,
  "page_size": 8,
  "total_pages": 2,
  "server_now": "2026-09-16T10:15:00"
}
```

### 12.3 会议详情（组织者视角，含纪要）

`GET /api/meetings/8`，调用者为组织者张伟。示例中 `participants` 只保留前 2 条、`action_items` 只保留前 1 条（实际返回全部）。该会议已结束但 `status='scheduled'`，因此组织者仍可看到 `check_in_code`，且 `permissions.can_edit`、`can_cancel`、`can_manage_participants`、`can_edit_minutes` 为 `true`；签到窗已关闭。

```json
{
  "id": 8,
  "title": "产品体验复盘会",
  "start_time": "2026-09-13T10:00:00",
  "end_time": "2026-09-13T11:00:00",
  "room_id": 1,
  "organizer_id": 2,
  "status": "scheduled",
  "created_at": "2026-09-11T02:00:00Z",
  "updated_at": "2026-09-11T02:00:00Z",
  "cancelled_at": null,
  "room_name": "星海会议室",
  "room_location": "A 座 5 层 · 501",
  "room_capacity": 12,
  "organizer_name": "张伟",
  "organizer_username": "zhangwei",
  "organizer_department_id": 1,
  "organizer_department": "产品研发部",
  "invitee_count": 4,
  "pending_count": 0,
  "accepted_count": 3,
  "declined_count": 1,
  "checked_in_count": 2,
  "has_minutes": true,
  "content": "复盘近期产品体验走查结果与用户反馈，聚焦新用户引导、列表筛选效率与移动端适配问题。",
  "agenda": "1. 用户反馈概览\n2. 新用户引导体验走查\n3. 移动端适配问题\n4. 改进项与优先级",
  "check_in_code": "TJTUHRFY",
  "cancelled_by_name": null,
  "organizer_title": "后端工程师",
  "organizer_email": "zhangwei@huixu.example",
  "organizer_employee_no": "A0002",
  "organizer_is_active": true,
  "room_description": "适合产品评审与研发例会，配备 75 英寸智能会议屏与视频会议终端。",
  "room_is_active": true,
  "state": "ended",
  "participants": [
    {
      "user_id": 3,
      "invitation_status": "accepted",
      "invited_at": "2026-09-11T02:00:00Z",
      "responded_at": "2026-09-12T02:00:00Z",
      "name": "李娜",
      "username": "lina",
      "employee_no": "A0003",
      "role": "employee",
      "title": "产品经理",
      "email": "lina@huixu.example",
      "phone": "13800000003",
      "is_active": true,
      "department_id": 1,
      "department_name": "产品研发部",
      "check_in_at": "2026-09-13T01:52:00Z",
      "checked_in": true
    },
    {
      "user_id": 4,
      "invitation_status": "accepted",
      "invited_at": "2026-09-11T02:00:00Z",
      "responded_at": "2026-09-12T02:00:00Z",
      "name": "孙悦",
      "username": "sunyue",
      "employee_no": "A0004",
      "role": "employee",
      "title": "前端工程师",
      "email": "sunyue@huixu.example",
      "phone": "13800000004",
      "is_active": true,
      "department_id": 1,
      "department_name": "产品研发部",
      "check_in_at": "2026-09-13T01:52:00Z",
      "checked_in": true
    }
  ],
  "my_invitation_status": null,
  "my_checked_in_at": null,
  "my_relation": "organizer",
  "permissions": {
    "can_edit": true,
    "can_cancel": true,
    "can_manage_participants": true,
    "can_edit_minutes": true,
    "can_respond": false,
    "can_check_in": false
  },
  "check_in_window": {
    "opens_at": "2026-09-13T09:30:00",
    "closes_at": "2026-09-13T11:00:00",
    "state": "closed",
    "is_open": false
  },
  "minutes": {
    "meeting_id": 8,
    "content": "会议复盘了近期产品体验走查结果与用户反馈，聚焦新用户引导、列表筛选效率与移动端适配三个问题。",
    "discussion": "1. 新用户首次创建会议的路径较长；\n2. 会议列表筛选条件不够直观；\n3. 移动端日历视图存在样式错位；\n4. 用户反馈渠道分散，闭环周期偏长。",
    "conclusions": "1. 将新用户引导优化列为下个迭代 P1 需求；\n2. 统一移动端与桌面端的状态标签规范；\n3. 建立每周一次的用户反馈评审机制。",
    "created_by": 2,
    "created_at": "2026-09-13T04:00:00Z",
    "updated_at": "2026-09-13T04:00:00Z",
    "created_by_name": "张伟",
    "action_items": [
      {
        "id": 4,
        "content": "整理高频反馈 Top 10 并更新需求池",
        "owner_id": 3,
        "position": 0,
        "created_at": "2026-09-13T04:00:00Z",
        "owner_name": "李娜",
        "owner_title": "产品经理",
        "owner_department": "产品研发部",
        "owner_is_active": true
      }
    ]
  },
  "server_now": "2026-09-16T10:15:00"
}
```

同一会议对不同身份的关键差异：

| 字段 / 行为 | 组织者（张伟） | 普通参会人（李娜） | 管理员（非组织者） |
|---|---|---|---|
| `my_relation` | `organizer` | `participant` | `admin`（若管理员也被邀请且非组织者则为 `participant`） |
| `check_in_code`（有效会议） | 字符串 | `null` | 字符串 |
| `check_in_code`（已取消会议） | `null` | `null` | `null` |
| `participants[].check_in_at` | 存在 | **键不存在** | 存在 |
| `participants[].checked_in` | 可见 | 可见 | 可见 |
| `my_checked_in_at` | 本人签到时间（如有） | 本人签到时间（如有） | 本人签到时间（如有） |
| `permissions.can_edit` / `can_cancel` / `can_manage_participants` | 有效会议为 `true` | `false` | 有效会议为 `true` |
| `permissions.can_edit_minutes` | 结束后的有效会议为 `true`，否则 `false` | `false` | **始终 `false`**，除非管理员本人就是组织者 |
| `minutes` | 可见 | 可见 | 可见 |

### 12.4 统计概览

`GET /api/statistics/overview`（管理员；`department_stats`、`room_stats` 此处各只展示前 2 条，实际返回全部）：

```json
{
  "scope": "global",
  "period": { "from": null, "to": null },
  "generated_at": "2026-09-16T10:15:00",
  "summary": {
    "total_meetings": 11,
    "upcoming": 4,
    "ongoing": 1,
    "ended": 5,
    "cancelled": 1
  },
  "status_breakdown": {
    "upcoming": 4,
    "ongoing": 1,
    "ended": 5,
    "cancelled": 1
  },
  "invitation": {
    "pending": 6,
    "accepted": 29,
    "declined": 5,
    "total": 40,
    "response_rate": 85.0,
    "acceptance_rate": 72.5
  },
  "checkin": {
    "expected": 21,
    "checked_in": 17,
    "not_checked_in": 4,
    "rate": 81.0
  },
  "department_stats": [
    {
      "department_id": 1,
      "department_name": "产品研发部",
      "employee_count": 4,
      "meeting_count": 5,
      "cancelled_count": 0,
      "ended_count": 3
    },
    {
      "department_id": 2,
      "department_name": "市场运营部",
      "employee_count": 2,
      "meeting_count": 2,
      "cancelled_count": 0,
      "ended_count": 1
    }
  ],
  "room_stats": [
    {
      "room_id": 1,
      "room_name": "星海会议室",
      "room_location": "A 座 5 层 · 501",
      "capacity": 12,
      "meeting_count": 3,
      "booked_minutes": 180,
      "checked_in_count": 2,
      "accepted_count": 7,
      "booking_share": 21.4
    },
    {
      "room_id": 2,
      "room_name": "远航会议室",
      "room_location": "A 座 6 层 · 608",
      "capacity": 20,
      "meeting_count": 4,
      "booked_minutes": 360,
      "checked_in_count": 7,
      "accepted_count": 12,
      "booking_share": 42.9
    }
  ],
  "total_booked_minutes": 840
}
```

---

## 13. 关键业务约束、状态机与一致性

### 13.1 角色与权限矩阵

| 操作 / 范围 | 普通员工 | 管理员（非组织者） | 管理员且为组织者 |
|---|---|---|---|
| 查看会议列表 | 仅自己组织或受邀的会议 | 全部 | 全部 |
| 查看会议详情 | 仅自己组织或受邀的会议 | 全部 | 全部 |
| 修改/取消会议、追加/移除参会人 | 仅本人组织的会议 | 任意有效会议 | 任意有效会议 |
| 查看 `check_in_code` | 仅本人组织且有效的会议 | 任意有效会议 | 任意有效会议 |
| 查看参会人 `check_in_at` | 仅本人组织的会议 | 任意会议详情 | 任意会议详情 |
| 查看纪要 | 本人组织或受邀的会议 | 任意会议 | 任意会议 |
| 创建/修改纪要 | 仅本人组织、已结束的有效会议 | **不可**（除非本人就是组织者） | 仅本人组织、已结束的有效会议 |
| 回复邀请 / 签到 | 仅作为受邀参会人时 | 仅作为受邀参会人时 | 仅作为受邀参会人时 |
| 维护部门/员工/会议室 | 不可 | 可 | 可 |
| 全局统计 `statistics/overview` | 不可（403） | 可 | 可 |

补充：

- 任意登录用户都可以创建会议并成为组织者；管理员身份不会自动让某场会议的组织者变成自己。
- 管理员非组织者可以修改/取消别人的会议、管理参会人，但**不能**代写该会议纪要；管理员可查看所有会议纪要。
- 非管理员访问无权会议时，列表直接隐藏；详情、纪要返回 `403 FORBIDDEN`。停用会议室对普通员工按 `404 NOT_FOUND` 处理（列表隐藏、日程 404）。
- “仅组织者/管理员”接口会先查会议是否存在（`404`），再检查组织者/管理员权限（`403`）；会议访问再检查参会关系。`/meetings/{id}/minutes` 的写权限只检查组织者，不把管理员视为可写。

### 13.2 会议状态与派生状态

- **存储状态 `status`**：只有 `scheduled`（有效）与 `cancelled`（已取消）。创建后恒为 `scheduled`；取消是单向的 `scheduled → cancelled`，无恢复或删除接口，数据库触发器阻止 `cancelled → scheduled`。
- **派生状态 `state`**：不落库，每次按当前服务器时间实时计算：

| `status` | 时间条件 | `state` |
|---|---|---|
| `cancelled` | 任意 | `cancelled` |
| `scheduled` | `now < start_time` | `upcoming` |
| `scheduled` | `start_time <= now < end_time` | `ongoing` |
| `scheduled` | `now >= end_time` | `ended` |

- `status='scheduled'` 的已结束会议仍保留 `check_in_code`（对组织者/管理员），且服务层允许继续修改/取消/管理参会人；是否可回复邀请由 `now < end_time` 决定，是否可签到由 `[start-30m, end)` 决定，是否可写纪要由 `ended` 决定。见 §15。
- `permissions` 是展示用派生结果，服务端各接口仍会独立校验权限；例如 `can_check_in=false` 并不代表签到接口会以同一顺序报错，具体以 §8 为准。

### 13.3 邀请状态机与参会记录

邀请状态只有 `pending`、`accepted`、`declined`，由数据库 `CHECK` 保证：

| 状态 | `responded_at` |
|---|---|
| `pending` | 必须为 `NULL` |
| `accepted` / `declined` | 必须非 `NULL` |

- 新建会议、追加新参会人、重新添加已移除的人：均以 `pending` 创建，`invited_at=now`（UTC），`responded_at=NULL`，发 `invitation` 通知。
- 受邀人回复：`pending → accepted`、`pending → declined`；会议结束前且未签到时，允许 `accepted ↔ declined` 改答（包括从 `accepted` 改回 `declined`）。同值重复回复不改时间戳。`can_respond` 只要求“在名单中 + 会议有效 + 未结束 + 未签到”，不要求当前状态为 `pending`。
- 已签到后回复一律 `409 ALREADY_CHECKED_IN`；已结束 / 已取消后回复分别 `409 MEETING_ENDED` / `MEETING_CANCELLED`。
- 会议时间/会议室变化：对所有当前参会人重置为 `pending`、`responded_at=NULL`；被移除者记录直接删除；新加入者 `pending`。
- 移除参会人、重新添加：移除删除原记录及其签到；重新添加会得到全新的 `pending` 记录（`invited_at` 更新）。
- 组织者不会自动出现在 `meeting_participants` 中；组织者若需要签到，必须自己被加入邀请名单并回复 `accepted`。

### 13.4 修改会议的重置与取消释放

- **仅文本变化**（`title`、`content`、`agenda`）或仅参会名单的变更，不重置现有邀请、不清空签到；仅新增者进入待确认、被移除者（及其签到）消失。
- **时间变化**（规范化后的 `start_time` 或 `end_time` 变化）或**会议室变化**（`room_id` 变化）：
  1. 更新会议字段；
  2. 删除该会议的全部 `attendances`；
  3. 所有当前 `meeting_participants` 记录设为 `pending`、`responded_at=NULL`；
  4. 为保留的原有参会人写入 `meeting_updated` 通知；新增人员只收到 `invitation`；
  5. 以上操作在同一 `BEGIN IMMEDIATE` 事务中完成，任一步失败整体回滚。
- 只传相同的时间/会议室值（规范化后相等）不触发重置。修改会议不会更换签到码，也不会清空已有纪要。
- **取消会议**：`scheduled → cancelled`，保留会议、参会记录、已有签到记录与纪要；会议室冲突只统计 `scheduled`，因此取消后原时间段立即释放；不删除任何历史记录。取消后当前参会人收到 `meeting_cancelled` 通知；所有写操作被阻止，详情中 `check_in_code=null`、`check_in_window.state="closed"`。
- **会议室占用**：冲突/可用性均基于半开区间严格相交 `existing.start_time < query.end_time AND existing.end_time > query.start_time`；首尾相接（`end == start`）允许；已取消会议不占用；数据库触发器与应用层检查双重保证。停用会议室不可用于新建/更换预约，但已有使用停用会议室的会议在“不更换会议室”的编辑中可保留。

### 13.5 `meeting_participants` 与 `attendances` 的一致性

1. `attendances` 的主键是 `(meeting_id, user_id)`，且以复合外键引用 `meeting_participants(meeting_id, user_id) ON DELETE CASCADE`。因此**不可能存在没有参会记录的签到**，同一人同一会议最多一条签到。
2. 数据库触发器 `trg_attendances_require_accepted` 要求插入签到时同一 `(meeting_id, user_id)` 的邀请状态为 `accepted` 且会议状态为 `scheduled`；服务层还校验：名单成员、已接受、未重复、签到窗口内。
3. 邀请回复与签到互斥：已有签到记录时，回复接口返回 `409 ALREADY_CHECKED_IN`，所以通过 API 不能在已签到后把状态改为 `declined`。
4. **修改时间/会议室**：删除该会议全部 `attendances`，同时把所有当前参会人重置为 `pending`；两项操作在同一事务内，旧签到不会残留。之后可重新接受、重新签到；签到时间按新一次签到重新记录。
5. **移除参会人**：`ON DELETE CASCADE` 会同时删除其 `attendances` 记录（包括已签到记录）；对应 `checked_in_count` 减少。接口不会单独提示“已签到人员被移除”；不发送通知。
6. **重新添加**：新增记录为 `pending`，没有旧签到，旧签到不会恢复。若新会议时间变化则同时触发全量清理。
7. **取消会议**：不会删除已有 `attendances` 与 `meeting_participants`；`checked_in_count` 仍反映历史签到。取消后触发器/接口阻止新增签到，`check_in_window` 为 `closed`，`check_in_code=null`。
8. **统计展示**：`checked_in_count` 来自 `attendances` 行数；`participants[].checked_in` 由 `check_in_at IS NOT NULL` 得到；管理者的 `participants[].check_in_at` 为实际 UTC 时间；普通参会人看不到他人的 `check_in_at`，只能看 `checked_in` 布尔值及自己的 `my_checked_in_at`。`statistics.overview.checkin` 则以已开始有效会议中 `accepted` 的参会记录为分母、其中存在签到者计数为分子。
9. 所有涉及上述多表变化的操作（创建、修改重置、取消、邀请回复、追加/移除、签到）都在显式事务中执行；失败会回滚。

### 13.6 纪要、通知与签到窗口

- 纪要：仅组织者可写；必须在会议结束后（`now >= end_time`）且会议未取消；管理员仅可查看。每次保存整体替换 `action_items`，把内容改写为提交顺序（`position` 从 0 连续编号）；待办责任人只要求用户存在，不要求是参会人；无效责任人导致整个保存回滚。另：纪要读取不限制“结束后”，只要纪要已存在且用户有会议访问权即可读取；`GET /minutes` 在无纪要时 404。
- 通知：`invitation`（创建时受邀、编辑新增受邀、追加参会人）；`meeting_updated`（时间/会议室变更时，原有保留参会人）；`meeting_cancelled`（取消时，当前全部参会人）。删除参会人、回复邀请、签到、写纪要不产生通知。通知只属于接收人；单条已读/全部已读只操作本人记录。
- 签到：窗口为 `[start_time - 30 分钟, end_time)`；只允许状态 `accepted` 的名单成员；签到码全系统唯一，输入不区分大小写并忽略非字母数字字符；同一会议同一用户只能签到一次；签到记录时间为 UTC；取消/时间/会议室变化导致旧签到失效（见 13.4/13.5）。会议已结束时，签到会先于窗口判定返回 `409 CHECK_IN_CLOSED`。

---

## 14. 调用顺序与测试方法

### 14.1 推荐调用顺序

1. 启动后端（默认 `http://127.0.0.1:8010`）：在项目根目录执行 `python -m backend`；首次运行会自动建库并写入演示数据（若需要重置演示数据，先执行 `python scripts/init_db.py --reset`，该操作会清空现有数据）。
2. `POST /api/auth/login` 获取 `token`（演示账号见 §1.4）。
3. 后续请求加 `Authorization: Bearer <token>`，先调 `GET /api/auth/me` 或 `GET /api/dashboard` 确认登录与数据。
4. 按业务顺序调用，例如：`GET /api/rooms/availability` → `POST /api/meetings` → 受邀人 `POST /api/meetings/{id}/respond` → `POST /api/check-ins`；组织者/管理员可在详情查看签到码与签到情况，最后可 `POST /api/meetings/{id}/cancel`。
5. 前端调用统一走相对路径 `/api/...`；浏览器跨域开发时默认允许来源为 `http://localhost:5173` 与 `http://127.0.0.1:5173`（可由 `MEETING_CORS_ORIGINS` 覆盖）。生产模式下前后端同源，无跨域问题。

### 14.2 PowerShell 示例

```powershell
$base = "http://127.0.0.1:8010/api"
$loginBody = @{ username = "zhangwei"; password = "Emp@123456" } | ConvertTo-Json
$login = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType "application/json" -Body $loginBody
$token = $login.token
$headers = @{ Authorization = "Bearer $token" }

# 带令牌查询会议列表；返回 JSON 对象，访问 items 即可
$meetings = Invoke-RestMethod -Uri "$base/meetings?scope=all&page=1&page_size=5" -Headers $headers
$meetings.items | Select-Object id, title, state, can_check_in

# 错误时捕获 HTTP 状态码与错误包络（PowerShell 7+ 示例）
try {
  Invoke-RestMethod -Uri "$base/statistics/overview" -Headers $headers
} catch {
  $_.Exception.Response.StatusCode.value__   # 403
  $_.ErrorDetails.Message                    # {"error":{"code":"FORBIDDEN",...}}
}
```

`curl.exe` 等价的最小示例（以下按 PowerShell 7+ 的引号传递方式；先登录拿到 token，再替换 `<token>`）：

```powershell
curl.exe -s -X POST "http://127.0.0.1:8010/api/auth/login" -H "Content-Type: application/json" -d '{"username":"zhangwei","password":"Emp@123456"}'
curl.exe -s "http://127.0.0.1:8010/api/auth/me" -H "Authorization: Bearer <token>"
```

前端 `fetch` 示例：

```js
const loginRes = await fetch('/api/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ username: 'zhangwei', password: 'Emp@123456' }),
});
const { token } = await loginRes.json();
const res = await fetch('/api/meetings?scope=all&page=1&page_size=5', {
  headers: { Authorization: `Bearer ${token}` },
});
const data = await res.json();
```

### 14.3 自动化测试

在项目根目录执行（使用 3.10+ Python，无需额外后端依赖）：

```powershell
python -m unittest backend.tests.test_services backend.tests.test_api -v
```

- `backend.tests.test_services`：服务层业务测试（权限、会议冲突/首尾相接、修改重置与签到清理、邀请与签到规则、纪要、通知、统计等）。
- `backend.tests.test_api`：真实 HTTP 集成测试（鉴权、错误契约、完整会议流程、统计与纪要接口）。
- 测试使用临时 SQLite 文件和临时端口，不会修改 `database/meeting.db` 演示数据。
- 现有浏览器端到端脚本 `._work/browser/e2e.mjs` 可在后端默认监听 `127.0.0.1:8010` 时执行，覆盖邀请接受、错误/正确签到、按部门邀请、改期重置、取消、纪要编辑、管理员维护、退出与移动端等界面链路；它要求 `._work` 下已安装的 Playwright 依赖与本机 Chrome，不属于仓库正式文档依赖。

---

## 15. 实现细节与已知差异（核对记录）

以下是阅读代码及现有测试时发现的、容易与接口文档常见预期或注释产生偏差的点（**只记录，不修改代码**）：

1. **默认端口注释不一致**：`backend/__main__.py` 中 `--port` 的帮助文字写“默认 8000”，实际 `backend/config.py` 的 `DEFAULT_PORT` 与 README 均为 **8010**；应以 `8010` 为准。
2. **`PUT /api/users/{id}` 不是普通的部分更新**：必须提交 `name`；省略 `title`/`email`/`phone` 会被清空为空串，而 `employee_no`、`department_id` 省略则保留；`role`、`username`、`password` 被忽略。调用方应按完整资料表单提交这三个字段。
3. **`PATCH /api/users/{id}/status` 缺少 `is_active` 会按 `false` 执行**，即意外停用目标账号；应始终显式传入布尔值。
4. **`PUT /api/rooms/{id}` 提交空 `name` 或空 `location`** 会通过服务层 `get_text(required=False)`，随后违反 SQLite `CHECK`；该 `IntegrityError` 被统一映射成 `409 DUPLICATE_ROOM`，而不是 422。
5. **`upcoming_count` 名不副实**：`GET /api/rooms` 的 `upcoming_count` 与 `GET /api/dashboard` 的 `summary.upcoming_count` 都按 `end_time > now` 统计，包含进行中的会议；而 `state=upcoming` 仅指 `start_time > now`。若需“尚未开始”严格口径，应使用 `state=upcoming` 或扣除 `ongoing_count`。
6. **已结束的有效会议仍可被修改、取消和调整参会人**：`update_meeting`、`cancel_meeting`、`add_participants`、`remove_participant` 只拒绝已取消，不检查 `now >= end_time`；详情中 `can_edit`/`can_cancel`/`can_manage_participants` 对 `scheduled` 的已结束会议仍为 `true`。只有回复邀请（`MEETING_ENDED`）、签到（`CHECK_IN_CLOSED`）和写纪要（`MEETING_NOT_ENDED`）受结束时间限制。创建/修改会议也不禁止过去的时间。
7. **`check_in_code` 的可见条件是“组织者/管理员 + `status='scheduled'`”，不是“会议尚未结束”**：已结束但未取消的会议对组织者/管理员仍返回签到码（测试 e2e 也直接读取进行中会议的码）；已取消会议对所有人为 `null`。普通参会人始终为 `null`。`check_in_window.state` 则按时间关闭。
8. **`GET /api/users?role=<非法值>` 静默忽略而不报 422**；`include_inactive` 对非管理员静默无效（普通员工始终只能看到启用账号）。`GET /api/departments/{id}` 对管理员默认包含停用成员，对普通员工只含启用成员。
9. **“按部门邀请”包含启用管理员**：`department_ids` 展开时只过滤 `department_id` 与 `is_active=1`，不限制 `role='employee'`；因此所选部门若有归属管理员，也会被邀请。且 `departments.employee_count` 与部门详情成员数也包含启用管理员；而统计 `department_stats[].employee_count` 只统计启用普通员工，两者口径不同。
10. **移除已签到参会人会让签到记录随之静默级联删除**：`attendances` 对 `meeting_participants` 使用 `ON DELETE CASCADE`，服务层在 `remove_participant` 中不加“已签到不可移除”的限制；历史签到不会保留，且无通知。相反，**取消会议不会删除**已有签到与参会记录（保留历史，`checked_in_count` 不变）。
11. **`invitee_ids` 与 `user_ids` 是两套字段**：创建/修改会议用 `invitee_ids` + `department_ids`，追加参会人用 `user_ids` + `department_ids`。另，修改会议时只传 `department_ids` 是“在原名单上追加部门成员”，不是替换；要清空名单须传 `invitee_ids: []` 且不传部门。
12. **`POST /meetings/{id}/cancel`、`POST /notifications/read-all`、`POST /notifications/{id}/read`、`DELETE /meetings/{id}/participants/{uid}`、`POST /auth/logout`** 均不需要请求体；若带请求体仍会被读取并解析，非法 JSON 会返回 400。
13. **会议室日程默认跨度**：`GET /rooms/{id}/schedule` 省略日期时默认 `from=今天`、`to=from+7 天`，两端都含，实际覆盖 **8 个自然日**（README 描述为“近 7 日”）；接口单次最多允许 366 天差值（含首尾最多 367 个自然日）。
14. **`PATCH` 与 `PUT` 的语义并不统一**：`PUT /meetings/{id}`、`PUT /rooms/{id}`、`PUT /departments/{id}` 是部分更新；`PUT /users/{id}` 则需要 `name` 且会清空省略的 `title/email/phone`；`PUT /meetings/{id}/minutes` 则每次全量替换待办并按提交顺序重排。集成时请按各接口说明提交，不要统一按 PUT 全量替换处理。
