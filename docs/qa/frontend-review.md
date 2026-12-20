# 企业会议管理系统前端 QA 审查报告（可用性 / 响应式 / 无障碍）

> **修复状态更新（主代理，2026-12-20 晚）**
> - P1-1 已修复：去掉通知卡片上的 `role=button`/`tabIndex`/冒泡 `onKeyDown`，将「查看会议详情」改为真实按钮；复测在「标为已读」上按 Enter 不再跳转。
> - P1-2 已修复：`MinutesModal` 校验失败时聚焦错误提示并滚动到可见位置（`role=alert` + `tabIndex=-1`）。
> - P1-3 已修复（`Field` 统一处理）：错误字段自动获得 `aria-invalid="true"` 与指向错误文本的 `aria-describedby`，错误文本带 `role="alert"`；新增员工、纪要等使用 `Field` 的表单随之生效。
> - P1-4 已修复：`Modal` 记录弹窗外的最近焦点，关闭时延迟一拍恢复；实测签到、纪要弹窗 Esc 后焦点回到触发按钮。
> - P1-5 已部分修复：报告中列出的 11 类说明性辅文统一改为 `#5a7064`、11px（对比度 ≥ 4.5:1）；其余 8.5–9px 的小型装饰/标签未逐一调整，列为已知轻微项。
> - P2 轻微项与未做真实读屏器抽测仍保留为已知局限；`frontend/dist` 已重新构建。
>
> 以下为审查时的原始发现与证据，供追溯。

- 审查日期：2026-12-20 21:20–21:36（Asia/Shanghai）
- 审查对象：`frontend/src`（React）与已构建的 `frontend/dist`，由独立后端服务 `http://127.0.0.1:8024` 提供
- 审查角色：独立前端 QA（只读审查，不修复代码）
- 约束遵守：未修改 `frontend/`、`backend/`、`database/` 源码，未触碰共享 `database/meeting.db`，未操作 8010 端口上的服务。只写入了本报告与 `._work/qa-frontend/` 下的脚本、数据、截图、日志。
- 独立环境：测试前现做 `init_database(reset=True, seed=True)`，临时库 `._work/qa-frontend/qa.db`；独立服务 `127.0.0.1:8024`（PID 31576）已在测试结束后终止，8024 当前无监听。
- 工具：`playwright-core` 1.49.1 + Chrome（`C:\Program Files\Google\Chrome\Application\chrome.exe`，headless）；脚本 `._work/qa-frontend/{sweep,flows,contrast}.mjs`，原始结果 `sweep.json` / `flows.json` / `login-tab-order.json`，截图目录 `._work/qa-frontend/shots/`（93 张）。除特别说明外，下文路径均相对工作目录。

## 分级口径

- **严重（P0）**：阻断主要流程、导致数据错误或页面不可用。
- **中等（P1）**：特定用户群（键盘/读屏）或特定场景（窄屏、表单错误）下功能受损，但有绕过路径或局部影响。
- **轻微（P2）**：体验、规范、文案与一致性层面的瑕疵。

## 一、结论摘要

| 级别 | 数量 | 编号 |
| --- | --- | --- |
| 严重（P0） | 0 | — |
| 中等（P1） | 5 | P1-1 ~ P1-5 |
| 轻微（P2） | 7 | P2-1 ~ P2-7 |

**优先修复**：P1-1（消息中心键盘激活「标为已读」被劫持为跳转）、P1-2（390 宽下会议纪要校验错误不可见）、P1-3（表单错误未与输入关联/未播报）、P1-4（部分弹窗关闭后焦点丢到 body）、P1-5（全站辅文对比度 2.45–3.43:1、字号 8.5–10.5px）。

**整体观感**：页面视觉完成度高，四个视口下主页面无页面级横向溢出、无截断、无运行时崩溃；弹窗尺寸适配良好；但键盘操作与读屏语义存在几处明确缺陷，移动端宽表格和极小辅文可读性偏弱。

---

## 二、已确认问题

### 中等（P1）

#### P1-1 消息中心：键盘在「标为已读」上按 Enter/Space 会跳到会议详情

- **页面/视口**：`/notifications`，1440×1000（`zhangwei`）；问题与视口无关，390 同样存在。
- **复现步骤**：
  1. 用 `zhangwei / Emp@123456` 登录，进入「消息中心」；
  2. 用 Tab 聚焦某条未读消息右下角的「标为已读」按钮；
  3. 按 `Enter`；重新载入页面后对下一条未读消息按 `Space`。
- **预期**：仅将当前消息标为已读，留在消息中心，焦点保持在原按钮/原消息。
- **实际**：按 `Enter` 后 URL 从 `/notifications` 跳到 `/meetings/3`；重新载入后按 `Space` 跳到 `/meetings/6`。根因是 `article.notification-item` 设了 `role="button"`、`tabIndex=0` 和冒泡的 `onKeyDown`，内部又嵌套 `<button>标为已读</button>`：按键冒泡到 article 后 `preventDefault()` 并调用 `openNotification`，拦截了内层按钮的原生键盘激活。`role=button` 内嵌 `<button>` 本身也是无效的嵌套交互结构（`NotificationsPage.jsx:180-230`）。
- **截图/证据**：`._work/qa-frontend/shots/1440-notifications.png`（操作前）、`._work/qa-frontend/shots/1440-notifications-after-enter.png`（Enter 后已跳到 `/meetings/3`）；`flows.json` → `employee1440.notificationEnter` / `notificationSpace` / `notificationStructure`。
- **建议**：去掉 `article` 上的 `role="button"`、`tabIndex`、`onKeyDown`，让标题成为链接、整卡点击仅作鼠标增强；或把「标为已读」「查看详情」拆成并列的真实按钮/链接。若保留冒泡处理，至少在最内层按钮的 `onKeyDown` 中 `stopPropagation()`，并避免 `role=button` 嵌套。

#### P1-2 390×844 会议纪要弹窗：保存校验错误出现在滚动区顶部，当前视口看不到

- **页面/视口**：`/meetings/8` →「编辑纪要」弹窗；390×844（`zhangwei`）。1440/768 因弹窗 body 不需滚动，错误可见；仅 390 复现。
- **复现步骤**：
  1. 打开 `/meetings/8`，点「编辑纪要」；
  2. 点「添加待办」，在新行填写内容但不选责任人；
  3. 滚动到弹窗底部，点「保存会议纪要」。
- **预期**：保存失败时错误立即可见，或自动滚动/聚焦到错误位置。
- **实际**：错误文本「请为第 3 条待办事项选择责任人」已写入 `.modal-body` 顶部的 `.form-alert[role=alert]`，但此时 body 停在底部（`clientHeight 685 / scrollHeight 884`），错误区在视口外，保存按钮点击后界面看起来毫无反应。390 截图 `390-minutes-row-error.png` 中看不到任何错误提示（只有初始打开的 `390-minutes.png` 能看到顶部说明）。`flows.json` → `employee390.minutesError`、`employee390.minutes.bodyScroll`。
- **截图**：`._work/qa-frontend/shots/390-minutes-row-error.png`、`._work/qa-frontend/shots/390-minutes.png`。
- **建议**：校验失败时把 `.modal-body` 滚到顶部并聚焦错误（`errorRef.current.focus(); scrollIntoView({block:'nearest'})`），或在待办行内联显示错误并在底部 toast；`role=alert` 可保留，但视觉上必须可见。

#### P1-3 表单错误没有 `aria-invalid` / `aria-describedby`，读屏无法收到错误信息

- **页面/视口**：`/organization` →「新增员工」弹窗，1440×1000 与 390×844（`admin`）；同类问题见 `/meetings/8`「编辑纪要」的待办行。
- **复现步骤**：新增员工 → 不填任何内容直接点「创建员工账号」→ 检查四个带错误字段与 `.field-error` 的 DOM 属性。
- **预期**：错误字段有 `aria-invalid="true"` 且 `aria-describedby` 指向错误文本；错误可用 `role=alert` / 错误摘要播报，必要时聚焦首个错误。
- **实际**：4 条 `.field-error`（姓名、账号、工号、密码）视觉上正常显示，但 `user-name`、`user-username`、`user-employee-no`、`user-password` 的 `aria-invalid` 与 `aria-describedby` 均为 `null`，`.field-error` 没有 `role` / `aria-live`，表单也无错误汇总；焦点仍停留在「创建员工账号」上，读屏用户得到的是「没有发生任何事」。纪要弹窗中待办责任人 `select` 同样缺少这两个属性（虽然该弹窗有顶部 `role=alert`，错误文本会被播报）。
- **截图/证据**：`._work/qa-frontend/shots/390-add-employee-errors.png`、`._work/qa-frontend/shots/1440-add-employee-errors.png`；`flows.json` → `admin1440.addEmployeeErrors`、`employee1440.minutesError`；`ui.jsx` 的 `Field` 未输出错误 id/aria 属性。
- **建议**：在 `Field` 统一生成 error id，输入组件自动挂 `aria-invalid` 与 `aria-describedby`；表单增加错误摘要（`role=alert` 或 `aria-live`）并在提交失败时聚焦第一个错误字段。

#### P1-4 关闭弹窗后焦点未归还触发按钮（3/5 场景丢到 `body`）

- **页面/视口**：`/meetings/1` 签到弹窗、`/meetings/8` 纪要弹窗、`/organization` 新增员工弹窗；1440×1000（视口无关）。
- **复现步骤**：从触发按钮打开弹窗 → Tab 若干次（实测 20–30 次，全程未逃出弹窗）→ 按 `Esc` 关闭 → 检查 `document.activeElement`。
- **预期**：焦点回到触发元素（「输入签到码签到」/「编辑纪要」/「新增员工」），键盘用户可继续原位置操作。
- **实际**：三处关闭后 `activeElement` 均为 `<body>`，下一次 Tab 从页面开头重新开始。对照组：参会人选择器关闭后回到「选择参会人员」，停用确认关闭后回到对应状态开关，说明 `Modal`（`ui.jsx:145-215`）没有统一的焦点保存/恢复逻辑，结果不一致。
- **截图/证据**：`._work/qa-frontend/shots/1440-modal-checkin.png`、`1440-minutes.png`、`1440-add-employee.png`；`flows.json` → `employee1440.checkinFocusAfterClose` / `minutesFocusAfterClose` / `pickerFocusAfterClose`，`admin1440.addEmployeeFocusAfterClose` / `disableFocusAfterClose`。
- **建议**：`Modal` 打开时记录 `document.activeElement`，关闭/卸载时恢复焦点（引用已卸载则回退到传入的 trigger ref）；关闭按钮、遮罩、Escape 三条路径统一走同一清理逻辑。可加 `returnFocusRef` 参数。

#### P1-5 全站辅文对比度偏低（2.45–3.43:1）且字号极小（8.5–10.5px）

- **页面/视口**：工作台、会议管理、会议详情、会议纪要、会议室、统计分析、参会人选择器等，所有视口。
- **复现步骤**：打开 `/meetings/new`、`/meetings/1`、`/statistics`、`/rooms`，查看表单提示、统计说明、选择器工号/部门/职位、签到规则、会议室描述等辅文；对照 WCAG AA 普通文本 4.5:1。
- **预期**：说明性文字清晰可读，对比度 ≥ 4.5:1（大字号 ≥ 3:1），字号不宜低于 11px。
- **实际**：按样式表声明的前景色/白色或近白底计算（非像素采样，渐变下数值略变，但均远低于 4.5:1）：

  | 位置 | 选择器 | 字号 | 颜色 / 背景 | 对比度 |
  | --- | --- | --- | --- | --- |
  | 选择器工号 | `.picker-person-no` | 9.5px | `#9ba9a1` / `#fff` | 2.45:1 |
  | 选择器部门备注 | `.picker-dept-note` | 9.5px | `#94a39a` / `#f7faf7` | 2.51:1 |
  | 会议列表组织者部门 | `.meeting-row-meta em` | 10.5px | `#95a39a` / `#fff` | 2.63:1 |
  | 统计脚注 | `.chart-footnote` | 9.5px | `#8a9c92` / `#fff` | 2.90:1 |
  | 选择器「部门 · 职位」 | `.picker-person-copy small` | 10px | `#899b91` / `#fff` | 2.93:1 |
  | 统计卡片说明 | `.stat-note` | 10.5px | `#8a9a91` / `#fff` | 2.95:1 |
  | 表格标题说明 | `.table-panel-heading p` | 10.5px | `#899a91` / `#fff` | 2.96:1 |
  | 签到规则 | `.checkin-rule-note` | 9.5px | `#889990` / `#fff` | 3.00:1 |
  | 表单提示 | `.field-hint` | 11px | `#89988f` / `#fff` | 3.02:1 |
  | 通知未读汇总 | `.notifications-count-note` | 10.5px | `#84988c` / `#fff` | 3.07:1 |
  | 会议室描述 | `.room-card-desc` | 10.5px | `#7c8f84` / `#fff` | 3.43:1 |

  响应式扫描还测到大量 8.5–9.0px 文本节点：390×844 统计页 8.5px×6、9px×10；工作台 9px×7；会议详情/纪要/通知 9px×8~9 等（`sweep.json` → `tinyText`）。作为对照，正文色 `#647a6e` 为 4.61:1、`#536a5d` 为 5.85:1，说明加深到 4.5:1 是可行的。
- **截图**：`._work/qa-frontend/shots/390-statistics-30d.png`、`390-meetings-new.png`、`390-picker-selected.png`、`390-dashboard-employee.png`。
- **建议**：说明性辅文统一提升到 11–12px，颜色调整为 ≥4.5:1（例如使用 `#647a6e` 一级）；低对比色只保留给纯装饰性文字/图标。重点覆盖 `stat-note`、`chart-footnote`、`field-hint`、`checkin-rule-note`、选择器次级信息和 `room-card-desc`。

---

### 轻微（P2）

#### P2-1 登录页「显示/隐藏密码」按钮不在 Tab 顺序中（`tabIndex={-1}`）

- **页面/视口**：`/login`，1440×1000（所有视口）。
- **复现步骤**：打开登录页，从页面首个输入框连续按 Tab；记录焦点顺序（`login-tab-order.json`）：`登录账号 → 登录密码 → 登录工作台 → 管理员演示 → 员工演示 → body`。密码框右侧的 `button.password-toggle` 设置了 `tabIndex={-1}`（`LoginPage.jsx:221-228`），始终无法用键盘聚焦，也就无法用键盘切换明文显示。
- **预期**：该按钮在 Tab 顺序内，Enter/Space 可切换，`aria-label` 已具备（「显示密码/隐藏密码」）。
- **实际**：键盘用户只能用鼠标点击才能显示/隐藏密码。
- **截图**：`._work/qa-frontend/shots/1440-login.png`；证据 `._work/qa-frontend/login-tab-order.json`。
- **建议**：移除 `tabIndex={-1}`（保留 `aria-label` 与 `aria-pressed` 更佳），确认 2px 绿色 `:focus-visible` 轮廓清晰可见。

#### P2-2 统计周期、参会人部门筛选的选中态没有程序化表达

- **页面/视口**：`/statistics` 与「选择参会人员」弹窗，1440×1000。
- **复现步骤**：在 `/statistics` 切到「近 30 天」，检查四个周期按钮；在选择器切到「产品研发部」，检查部门按钮。
- **预期**：读屏能获知当前选中的周期/部门（如 `aria-pressed` 或 `role=tab` + `aria-selected`）。
- **实际**：周期按钮只通过 `class="period-active"` 表示选中，`aria-pressed`、`aria-selected` 均为 `null`；部门按钮同样只有 `picker-dept-active` 类，`aria-pressed`、`aria-current` 均为 `null`。视觉用户正常，读屏用户无法判断当前选择。
- **截图/证据**：`._work/qa-frontend/shots/1440-statistics-30d.png`、`390-picker-selected.png`；`flows.json` → `admin1440.statsPeriodSemantics`、`employee1440.pickerSelected.deptStates`。
- **建议**：周期按钮加 `aria-pressed={period === item.key}`（容器保持 `role=group`）；选择器部门按钮加 `aria-pressed`，或改用 `role=tablist` 模式。

#### P2-3 `role="tab"` 页签未实现完整键盘模式

- **页面/视口**：会议管理（4 个页签）、组织与员工（2 个）、消息中心（2 个），1440×1000/390×844。
- **复现步骤（代码核对 + 人工点击）**：Tab 聚焦到 `role="tab"` 后按左右方向键，无切换；仅能逐个 Tab 后 Enter/Space。源码中 tab-bar 只有 `onClick`，没有 `onKeyDown`，也没有 `aria-controls`、`tabpanel`、`tabIndex` 管理。
- **预期**：按 ARIA tabs 模式实现左右箭头切换，或放弃 `role=tab`，改为普通按钮组 + `aria-pressed`。
- **实际**：有 `role=tablist` / `role=tab` / `aria-selected`，但缺少箭头导航与关联面板，属于不完整的 ARIA 模式。
- **截图**：`._work/qa-frontend/shots/390-meetings-employee.png`、`390-organization-employees.png`、`390-notifications.png`。
- **建议**：补全 tabs 键盘逻辑（Left/Right/Home/End、roving tabindex、`aria-controls` 与 `tabpanel`）；若成本高，直接使用按钮组 + `aria-pressed` 更稳妥。

#### P2-4 390 宽下宽表格只能横向滚动，关键列默认不可见且无提示

- **页面/视口**：`/meetings/1` 参会人员表、`/organization` 员工表，390×844。
- **复现步骤**：以 `zhangwei` 打开会议详情查看「参会人员」；以 `admin` 打开「组织与员工」查看员工表。
- **预期**：窄屏下关键信息（邀请状态/签到时间/操作；员工/工号）可直接看到，或至少有明显的横向滚动提示。
- **实际**：页面本身无横向溢出（`scrollWidth - innerWidth = 0`），但表格被包在横向滚动容器里：`.participants-table` 最小宽度 650px、`.admin-table` 最小宽度 1020px（`styles.css:4304`、`5453`）；390 下员工表容器 `clientWidth 362 / scrollWidth 1020`。默认只看到「参会人」列/「账号状态+操作」列，其余关键列要横向滑动才能看到，且没有滚动提示。截图 `390-meeting-detail-ongoing.png` 只显示「参会人」列；`390-organization-employees.png` 是自动探针把容器滚到右侧后的状态。
- **截图/证据**：`._work/qa-frontend/shots/390-meeting-detail-ongoing.png`、`390-organization-employees.png`；`flows.json` → `admin390.tableScroll`。
- **建议**：≤600px 改为卡片列表/堆叠行；至少给滚动容器加渐隐遮罩或「左右滑动查看」提示，并固定首列。此问题不影响可访问性（滚动容器可达），主要是移动端阅读效率。

#### P2-5 签到码长度校验不一致：文案与输入框为 8 位，按钮在 6 位就可用

- **页面/视口**：`/meetings/1` →「会议签到」弹窗，所有视口。
- **复现步骤（静态确认，未实跑 6 位提交）**：打开签到弹窗，输入 6 位字符即可看到「确认签到」按钮由禁用变为可用（`MeetingDetailPage.jsx:220` 条件为 `code.length < 6`）；而 placeholder 写「请输入 8 位签到码」，输入框 `maxLength={8}`，提示文案也说 8 位。6–7 位会发出请求后由后端报错。
- **预期**：前端与服务端一致，满 8 位才允许提交（或把文案/提示改为实际规则）。
- **实际**：输入 6–7 位即可提交，产生一次可避免的错误请求。
- **截图**：`._work/qa-frontend/shots/1440-modal-checkin.png`、`390-checkin.png`。
- **建议**：把禁用条件与错误判断都改为 `code.length < 8`；与服务端规则对齐。

#### P2-6 登录页展示区「今日议程」日期为硬编码

- **页面/视口**：`/login`，1440×1000（及 390）。
- **复现步骤**：打开登录页看左侧展示区：`今日议程` 下固定显示「12 月 20 日 · 星期日」（`LoginPage.jsx:96-97` 字面量）。2026-12-20 恰为周日，所以本次看起来正确；跨日/跨年后仍是 12 月 20 日，会成为过期信息。
- **预期**：动态显示当前日期，或改成「示例议程」/不写「今日」。
- **实际**：硬编码日期，仅今天碰巧正确。
- **截图**：`._work/qa-frontend/shots/1440-login.png`、`390-login.png`。
- **建议**：用 `formatMonthDay(new Date(), { weekday: true })` 生成，或改为不含具体日期的示意文案。

#### P2-7 统计周期日期使用 ISO 格式，与全站中文日期格式不一致

- **页面/视口**：`/statistics`，390×844/1440×1000。
- **复现步骤**：切到「近 30 天」，读上方说明。
- **预期**：日期格式与全站一致（如「11月21日 至 12月20日」）。
- **实际**：显示 `统计周期：近 30 天（2026-11-21 至 2026-12-20）`，而详情、弹窗、表格等处均为「12月20日 周日」中文格式；日期本身正确（30 天区间含首尾），仅风格不统一。
- **截图/证据**：`._work/qa-frontend/shots/390-statistics-30d.png`；`flows.json` → `admin390.stats30d.meta`。
- **建议**：统一走 `formatMonthDay` 输出中文日期，或在全站统一 ISO 风格。

---

## 三、已覆盖且未发现问题的方面

### 1. 四视口页面级响应式扫描（64 个页面状态）

- 视口：1440×1000、1280×800、768×1024、390×844。
- 员工（`zhangwei`）：登录页、工作台、会议管理、发起会议、会议详情（进行中 #1）、会议详情（有纪要 #8）、会议室、消息中心、个人中心。
- 管理员（`admin`）：工作台、会议管理、组织与员工（员工页签）、组织与员工（部门页签）、会议室、统计分析、会议详情 #8。
- 结果：**64/64 状态 `document.documentElement.scrollWidth - window.innerWidth <= 1`（无页面级横向溢出）**；未检出叶子文本 `text-overflow: ellipsis`/`overflow:hidden` 截断；无 `NaN`/`undefined`/`Invalid Date`/`[object Object]`；无控制台错误、无 pageerror、无非预期失败请求。仅有的 400/console 错误来自流程中“故意输错签到码”的预期校验，不属于缺陷。
- 各页完整截图：`._work/qa-frontend/shots/{1440|1280|768|390}-*.png`；度量数据：`sweep.json`。侧栏移动抽屉未在本次自动化中重新展开复测（已有截图 `._work/screens/24-mobile-sidebar.png` 可参考）。

### 2. 弹窗/模态在窄屏与桌面下的适配

- 测试弹窗：签到、选择/添加参会人、编辑会议纪要、新增员工、重置密码、停用账号确认、添加会议室、会议室预约日程。
- 390×844 下全部 `fitsViewport = true`，底部操作按钮均在视口内可点；内容超高时由 `.modal-body` 内部滚动，页脚固定可见（未出现弹窗超出视口/按钮不可达）：
  - 签到弹窗 `213–631`；选择器 `63–782`（底部按钮 `731–771`，body `529/529` 不滚动）；纪要 `8–836`（body `685/884` 可滚动，底部按钮 `785–825`）；新增员工 `8–836`（body `666/857`，底部按钮 `785–825`）；重置密码 `205–639`（底部按钮 `588–628`）；停用确认 `313–531`（`480–520`）；添加会议室 `91–753`（`702–742`）；预约日程 `188–656`（刷新按钮 `611–645`）。
- 768×1024：选择器 `185–839`、纪要 `29–995`、新增员工 `24–1000`，均在视口内；1440 下签到 `312–688`、新增员工、选择器、重置密码、停用确认均适配。
- 选择器底部按钮与长表单内容的可达性均通过实测点击；390 下部门筛选条为内部横向滚动（`client 338 / scroll 599`），属设计行为，无页面溢出。

### 3. 对话框语义、初始焦点、Tab 循环、Escape 与 label

- 所有被测弹窗均有 `role="dialog"`、`aria-modal="true"`、`aria-label`（等于可见标题）；`aria-labelledby` 未用，但可访问名称正确。
- Escape 关闭：签到、选择器、纪要、新增员工、停用确认实测均关闭；打开后初始焦点符合预期：签到 `#checkin-code`、选择器搜索框、纪要 `#minutes-content`、新增员工 `#user-name`、重置密码 `#reset-password`。
- 在对话框内连续按 Tab 25–60 次，**未发现焦点逃出弹窗**（签到 25 次、选择器 60 次、纪要 25 次、新增员工 30 次、停用确认 20 次，均在弹窗内循环；Chromium 下实测通过）。
- 表单 label 关联：签到 `#checkin-code`→「签到码」；纪要三个字段（会议内容/讨论事项/会议结论）；新增员工各字段；重置密码字段；选择器搜索框使用 aria-label —— 均能取得可访问名称。
- 签到错误：输入 `BADCODE1` → 弹窗内 `role=alert` 显示「签到码不正确，请核对后重新输入」。
- 新增员工空提交：4 条内联错误正常显示（可读性层面见 P1-3）；选择器「全选产品研发部」→ 4 人已选、4 个 chip、底部「完成选择（4）」；搜索无结果空态「没有找到匹配的员工」正常。
- 选择器 `aria-pressed` 在人员按钮上正确反映选中；人员/移除按钮可访问名称完整。

### 4. 关键快捷流程冒烟

- **登录**：两个演示账号（`admin`、`zhangwei`）均通过 UI 登录成功；未登录访问受保护页跳 `/login`（既有 e2e 参考，本次以登录后遍历为主）。
- **发起会议页**：默认时间、时长、会议室可用性列表加载正常（星海会议室被正确标为「已被占用 · 21:37–22:37」而禁用）；选择器流程在 1440/390 正常；参会人数/容量提示存在。
- **会议详情**：进行中 #1 签到入口、会议纪要 #8 编辑、参会人员表、签到码/签到窗口、侧栏信息展示正常；签到弹窗错误态正常；未执行签到成功提交（避免扩写临时库，后端已有 e2e 覆盖）。
- **管理页表格**：组织与员工 11 人/10 启用/1 停用，部门 5，与统计口径一致；排序、列布局、状态开关/编辑/重置密码按钮均有可访问名称；空态与搜索筛选样式正常（未逐一触发全部筛选空态）。
- **统计切换**：全部时间 → 近 30 天 → 近 90 天 → 今年以来均成功切换，`统计周期` 与 `数据更新时间` 更新、无 NaN；30 天区间 `2026-11-21 至 2026-12-20` 正确（含首尾 30 天）。数值交叉核对一致：7 场 = 已结束 5 + 进行中 1 + 未开始 1；邀请 29 = 已接受 23 + 待确认 1 + 已拒绝 5，确认率 (23+5)/29=96.6%；签到 17/21=81%；会议室累计 2+4.5+3=9.5 小时。
- **文案/日期**：逐页阅读未发现明显错别字；星期（2026-12-20 周日）、时长、签到窗口时间、30 天范围计算正确；仅存在 P2-6、P2-7 两处一致性问题。

---

## 四、未覆盖与限制

- 未做完整 axe-core 自动审计，未用真实读屏器（NVDA/VoiceOver）复核；P1-3、P2-2、P2-3 属 DOM/ARIA 语义检查结论，建议修复后再用读屏抽测。
- 对比度为样式表颜色的理论计算（对白/近白底），未做像素采样，渐变背景下会有小幅偏差；但样例低于 4.5:1 的幅度较大（2.45–3.43），结论不受影响。
- 未测试真实触屏设备、浏览器缩放 200%/400% 重排、高对比度/强制配色模式；未重新展开移动侧栏抽屉。
- 仅覆盖 `zhangwei` 与 `admin` 两个账号、当前时间点 seed 数据；未覆盖所有员工角色/所有会议状态组合、全部空态/错误态；1280 下未单独打开弹窗（页面布局已扫，弹窗在 1440/768/390 实测）。
- 本次未提交会议创建、未完成有效签到、未执行停用/删除/取消等写操作（临时库保持基本干净；仅错误签到校验与通知键盘测试产生预期响应）。这些后端规则由其他 QA/既有 `e2e.mjs` 覆盖。

## 五、复现方式与产物

```powershell
# 1) 初始化独立临时库（测试开始前现做）
$env:MEETING_DB_PATH = (Join-Path (Get-Location) '._work\qa-frontend\qa.db')
py -c "from backend.db import init_database; init_database(reset=True, seed=True)"
# 2) 启动独立服务（8024，不使用 8010）
py -m backend --host 127.0.0.1 --port 8024
# 3) 复跑（服务运行时，在工作目录下）
node ._work/qa-frontend/sweep.mjs   # 四视口布局扫描 -> sweep.json + shots/
node ._work/qa-frontend/flows.mjs   # 弹窗/键盘/冒烟 -> flows.json + shots/
node ._work/qa-frontend/contrast.mjs # 对比度计算
```

- 脚本与结果：`._work/qa-frontend/{lib,sweep,flows,contrast,analyze,extract,extract2}.mjs`、`sweep.json`、`flows.json`、`sweep.log`、`flows.log`、`login-tab-order.json`、`server.err.log`、`server.out.log`、`server.pid`。
- 截图：`._work/qa-frontend/shots/`（共 93 张）。
- 服务已停止：PID 31576 已终止，8024 端口确认无监听。

> 说明：本次审查严格只读，未修改 `frontend/`、`backend/`、`database/` 下任何源码或共享数据库；所有写入均在 `._work/qa-frontend/` 与本报告内。P1-2、P1-4 的证据同时见 `flows.json` 中的原始字段；截图因自动化滚动探针可能停在滚动容器的非初始位置（如 `390-organization-employees.png` 为滚到右侧后的状态），已在对应条目说明。
