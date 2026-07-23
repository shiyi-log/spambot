# Telegram 账号状态助手开发计划

## 1. 目标与完成定义

目标是在当前项目实现一个独立、明确标注为非官方的 Telegram 账号状态助手，复现已采集的 `@SpamBot` 状态机和 Reply Keyboard 交互。

首版完成必须同时满足：

- 采集基线可逐字符验证；所有回复和按钮显示文案可在管理端编辑、预览、发布和回滚。
- `unrestricted`、`limited_until`、`unknown` 三种账号状态可由 fixture 控制。
- `/start` 会重新查询状态并重置旧会话。
- 错误状态输入不会越权进入其他分支。
- 机器人身份明确为非 Telegram 官方产品。
- 本地测试、轮询启动和 Telegram 测试账号验收均有可复现记录。
- 管理前端可以完成用户状态维护、回复预览、证据查看、审计查询和系统设置。
- 管理端写操作全部经过认证、RBAC、服务端校验和审计记录。
- Telegram Bot 的实际回复与按钮保持英文；管理后台界面同时显示中文与 English。
- Telegram 用户在首次及后续交互时自动采集，已存在的管理员限制状态不会被覆盖。
- 对话记录按 Telegram 用户分组，并可展开查看该用户的状态转换事件。
- 证据矩阵继续作为内部/API 能力保留，但不在管理后台导航和页面中显示。

## 当前执行状态（2026-07-23）

- 阶段 0-6：已实现并通过 40 个后端测试，总语句覆盖率 92%；FastAPI 已提供认证、RBAC、管理员管理、用户状态、对话、持久化草稿、内容版本、证据、审计、设置和运行状态接口。
- 阶段 4-5：已实现 aiogram Dispatcher、MemoryStorage、数据库/fixture provider、内容版本锁定和对话事件记录；自动化覆盖无限制、受限、无效输入和 provider 故障。
- 阶段 5：录制流程 fixture 已逐项断言输入、完整回复、键盘二维布局、下一状态和证据等级；状态机一致性、重复 `/start`、会话 TTL、provider 故障、未采集分支和发布占位符保护均已通过自动化验证。
- 阶段 7：已实现轻量 Vue 3/Vite/TypeScript/Element Plus 管理端；后台关键导航、页面标题和字段采用中英双语显示，证据矩阵不在后台显示；组件按需导入、路由懒加载，2 个单元测试、8 个隔离 Playwright 流程、真实 API 发布联调、类型检查、lint 和构建已通过。
- 用户与对话：Bot 交互会幂等采集 Telegram user ID 和显示名，新用户默认 `unknown`，不会覆盖管理员状态；对话 API 与页面按用户分组展示。
- 数据层：Alembic 已在临时 SQLite 数据库完成 `upgrade head` 与 `downgrade base` 实测。
- 阶段 8：待独立 BotFather 测试 token 和测试用户 ID；代码不读取或打印官方 `@SpamBot` 会话，也不宣称官方身份。
- 运行配置：Bot Token 已支持管理端只写保存、Telegram 在线校验、加密持久化、立即启动/重启、清除和服务重启恢复；Token 不通过读取 API、审计日志或前端状态返回。
- 阶段 9：部署拓扑、PostgreSQL/Redis 和多实例策略待真机验收后决定。

## 2. 技术基线

- Python 3.12
- uv 管理依赖和虚拟环境
- aiogram 3.x
- FastAPI
- pydantic-settings
- aiogram MemoryStorage（首版）
- SQLAlchemy 2.x + Alembic
- SQLite（开发）/ PostgreSQL（部署）
- 数据库 restriction provider + JSON fixture provider（测试）
- pytest + pytest-asyncio
- ruff
- Vue 3 + Vite + TypeScript + Element Plus
- Vue Router + Pinia + TanStack Vue Query
- pnpm + Playwright

首版需要管理前端编辑状态，因此从一开始引入 SQLAlchemy 和 Alembic。会话 FSM 仍使用 MemoryStorage；只有确认需要多实例或跨重启保存会话时再引入 Redis。

## 3. 阶段计划

### 阶段 0：工程初始化

任务：

- 初始化 `backend/pyproject.toml`、Python 3.12 环境和 `uv.lock`。
- 建立 `backend/app/`、`backend/tests/`、`backend/fixtures/` 和 `admin-web/` 目录。
- 用 Vite 初始化独立轻量管理前端，只安装当前页面需要的依赖。
- 创建 `.gitignore`、`.env.example` 和最小运行入口。
- 配置 pytest、pytest-asyncio 和 ruff。
- 配置 pnpm、TypeScript、前端 lint 和 Playwright。
- 增加不含密钥的配置加载测试。

交付物：

- 可执行 `uv sync`。
- 可执行 `uv run pytest`。
- 可执行 `uv run ruff check .`。
- 可执行 `pnpm lint` 和 `pnpm typecheck`。
- 缺少 `BOT_TOKEN` 时给出清晰错误，且不打印敏感值。

退出标准：工程检查和空测试框架全部通过。

### 阶段 1：领域模型与精确文案

任务：

- 定义 `RestrictionKind`、`RestrictionStatus` 和 `ConversationState`。
- 固化采集英文消息与按钮的 reference baseline，并定义稳定 message/button key。
- 实现跨平台 UTC 截止时间格式化。
- 为每条文案标记 `exact-current`、`exact-history`、`unverified` 或 `project-owned`。
- 增加文案、Unicode 标点、空行和日期格式测试。

交付物：

- `app/domain/states.py`
- `app/messages/en.py`
- `tests/test_messages.py`

退出标准：所有 reference baseline 与技能状态机逐字符一致；内部 key 稳定；未采集分支没有伪造的“官方文案”。

### 阶段 2：纯状态机与键盘

任务：

- 实现不依赖 aiogram 的纯 transition 函数。
- 实现四组 Reply Keyboard 和终态键盘移除。
- 保证 `Yes` / `No` 同一行，其他已观察按钮按原布局排列。
- 实现无效状态输入的确定性回退。
- 为每个状态、输入、下一状态和键盘二维数组编写参数化测试。

交付物：

- `app/domain/transitions.py`
- `app/keyboards/status.py`
- `tests/test_transitions.py`
- `tests/test_keyboards.py`

退出标准：状态转换和键盘测试 100% 覆盖所有已实现分支。

### 阶段 3：数据库与状态提供器

任务：

- 定义 `RestrictionStatusProvider` 协议。
- 建立管理员、用户限制状态、会话事件、project-owned 文案、审计日志和系统设置表。
- 创建首个 Alembic migration。
- 实现数据库 provider。
- 建立 content item、content version 和 publication 数据模型。
- 实现 JSON fixture provider。
- 支持按 Telegram user ID 返回 `unrestricted`、`limited_until` 或 `unknown`。
- 校验 `limited_until` 必须带时区且为 UTC 可转换时间。
- 实现 provider 不可用时的项目自有错误回复。
- 确认解释按钮不会写回账号状态。

Fixture 示例：

```json
{
  "default": {"kind": "unrestricted"},
  "users": {
    "10001": {"kind": "limited_until", "limited_until": "2026-08-01T12:00:00Z"},
    "10002": {"kind": "unknown"}
  }
}
```

交付物：

- `app/providers/restriction.py`
- `app/models/`
- `app/migrations/`
- `fixtures/restrictions.example.json`
- `tests/test_restriction_provider.py`

退出标准：迁移可从空库执行，数据库与 fixture provider 契约测试一致，三种状态和配置错误均有测试。

### 阶段 4：aiogram 接入

任务：

- 实现 `/start` handler，并在每次调用时重置 FSM。
- 按当前 FSM 状态精确匹配按钮文字。
- 接入 MemoryStorage。
- 统一异常处理、结构化日志和优雅退出。
- 增加 polling 启动入口。
- 确保旧键盘文字在错误状态只进入回退，不被全局 handler 捕获。

交付物：

- `app/main.py`
- `app/handlers/status.py`
- `app/config.py`
- `tests/test_status_handlers.py`

退出标准：使用模拟 Telegram Update 的 handler 测试覆盖全部已实现路径，不需要真实 bot token。

### 阶段 5：对话快照与回归验收

任务：

- 建立 transcript fixture，记录输入、输出、键盘、next state 和 evidence level。
- 覆盖两条无限制分支和已知受限分支。
- 覆盖 provider 异常、未知用户、过期会话和重复 `/start`。
- 将实测输出与状态机规范对比。
- 输出 parity matrix，明确 exact、equivalent、project-owned、unverified。

必须覆盖的流程：

1. `/start` → `Cool, thanks`
2. `/start` → `But I can’t message non-contacts!` → `Yes`
3. `/start` → `But I can’t message non-contacts!` → `No`
4. limited `/start` → `Why was I reported?` → `Tell me more`
5. 错误状态发送历史按钮 → generic fallback
6. provider 故障 → project-owned error

交付物：

- `tests/fixtures/transcripts/`
- `tests/test_transcript_parity.py`
- `docs/parity-matrix.md`

退出标准：`pytest`、ruff 和 transcript parity 全部通过，无 snapshot 漂移。

### 阶段 6：FastAPI 管理 API

任务：

- 实现管理员登录、登出、当前用户和会话过期。
- 实现 `viewer`、`operator`、`admin` RBAC。
- 实现概览、Telegram 用户、限制状态、对话事件、文案、证据矩阵、审计日志、设置和运行状态 API。
- 实现全部回复/按钮的草稿、预览、发布、版本历史和回滚 API。
- 发布时校验按钮唯一性、保留命令、占位符和 Telegram 长度限制。
- 写接口增加 CSRF、乐观锁、审计日志和敏感字段过滤。
- 生成稳定 OpenAPI 契约。

交付物：

- `backend/app/api/`
- `backend/app/auth/`
- `backend/tests/test_admin_api.py`
- OpenAPI schema

退出标准：资源 API、权限矩阵、并发冲突、CSRF 和敏感字段测试全部通过。

### 阶段 7：轻量 Vue 管理前端

任务：

- 建立最小应用壳、登录态、权限路由、侧栏、顶部栏和 API client。
- 实现登录、概览、Telegram 用户、状态编辑、按用户分组的对话记录、文案与按钮、审计日志和系统设置页面；证据矩阵仅保留内部/API，不在管理后台显示。
- 状态编辑提供最终消息与 Reply Keyboard 预览。
- 所有回复和按钮显示文案支持草稿编辑，并展示采集基线、内部 key、证据等级和触发目标。
- 实现差异预览、发布确认、版本历史、回滚和恢复采集基线。
- 实现加载、空数据、错误、403、409 版本冲突和 token 失效状态。
- 用 Playwright 覆盖主要工作流和 1440px/390px 布局。

交付物：

- `admin-web/`
- `admin-web/tests/e2e/`
- `docs/admin-frontend-selection.md`

退出标准：权限与 API 一致，全部文案和按钮都有修改入口，发布/回滚和旧会话兼容通过测试，桌面和移动端无重叠。

### 阶段 8：Telegram 测试机器人与管理端联动验收

前置条件：用户提供或本机已安全配置独立 BotFather 测试机器人的 token。不得使用 `@SpamBot` 名称、头像或官方身份说明。

任务：

- 配置非官方机器人名称、头像和 profile description。
- 使用测试用户 ID 分别配置 unrestricted 与 limited fixture。
- 通过管理前端修改测试用户状态，并确认机器人 `/start` 读取最新数据库状态。
- 在 Telegram 客户端逐项点击所有当前实现按钮。
- 核对按钮行布局、键盘移除、UTC 时间和重复 `/start`。
- 检查日志中没有 token、手机号、session 或 API hash。
- 记录测试日期、bot username、代码版本和结果，不记录 token。

交付物：

- `docs/telegram-acceptance-report.md`
- 脱敏运行日志或截图证据

退出标准：真机路径与自动化快照一致；机器人身份不会导致官方身份混淆。

### 阶段 9：部署准备（按需）

首版真机验收后再决定是否执行。

任务：

- 明确部署目标和运行方式（systemd、Docker 或托管平台）。
- 明确 bot、FastAPI、admin-web、PostgreSQL 的部署拓扑。
- 将 MemoryStorage 是否替换为 Redis 作为单独决策。
- 增加健康检查、重启策略、日志轮转和最小权限。
- 制定 token 轮换、回滚和故障响应步骤。

退出标准：部署环境可重启恢复，敏感配置只通过环境变量或密钥管理系统注入，且存在验证过的回滚方式。

## 4. 未采集分支策略

以下按钮缺少正确状态下的后续回复证据：

- `OK`
- `I was wrong, please release me now`
- `I understand, thanks`

开发时采用以下规则：

1. 保留按钮文案和键盘位置。
2. 首版后续回复使用明确标记为 `project-owned` 的结束或帮助提示。
3. 不实现自动申诉、自动解限或误导性承诺。
4. 将分支标为 `unverified`，不计入精确复现率。
5. 后续获得合法真实会话证据时，单独更新状态机、测试和 parity matrix。

## 5. 质量门槛

每个阶段合并前必须满足：

- `uv run pytest`
- `uv run ruff check .`
- `uv run python -m app.main --check`（阶段 4 起）
- `pnpm lint && pnpm typecheck && pnpm test:e2e`（阶段 7 起）
- 不提交 `.env`、token、Telegram session、API hash 或真实手机号。
- 新增行为必须同时更新测试和相应文档。
- 精确复现文案不得在没有证据时修改或补写。
- 运营修改不能覆盖采集基线，必须生成新版本和审计记录。

目标覆盖率：领域状态机和 provider 分支覆盖率 100%；项目整体语句覆盖率不低于 90%。覆盖率数字不是替代验收，键盘二维布局和 transcript 快照仍需独立断言。

## 6. 风险与应对

| 风险 | 影响 | 应对 |
| --- | --- | --- |
| 无法读取 Telegram 官方限制状态 | 无法成为官方查询替代品 | 使用清晰命名的项目状态 provider，并在产品文案中说明来源 |
| 未采集按钮分支 | 无法宣称完整 1:1 复现 | 标记 `unverified`，使用 project-owned 行为，持续维护证据矩阵 |
| Unicode 标点或换行漂移 | 快照与原行为不一致 | 单一消息常量来源，逐字符测试 |
| Reply Keyboard 旧按钮残留 | 错误状态可能误触发 | 服务端检查 FSM，终态主动移除键盘 |
| Token 泄露 | 机器人账号被接管 | 环境变量注入、日志脱敏、`.env` 忽略、定期轮换 |
| 冒充官方身份 | 用户误解及平台风险 | 独立品牌、非官方说明、禁止使用官方用户名与头像 |
| 持久化组件增加复杂度 | 数据迁移和运维成本上升 | 状态与审计首版使用 SQLAlchemy；FSM 暂用 MemoryStorage，达到多实例条件后才引入 Redis |
| 前端基础能力重复建设 | 登录、权限和表格封装耗时 | 只封装已出现两次以上的能力，优先使用 Element Plus 与标准 Router/Pinia 模式 |
| 前后端权限不一致 | UI 隐藏但 API 仍可越权 | 后端 RBAC 为最终裁决，Playwright 与 API 权限测试双重覆盖 |

## 7. 依赖与决策点

无需 Telegram 凭据即可完成阶段 0-7。

阶段 8 需要：

- 一个独立 BotFather 测试机器人。
- 安全注入的 `BOT_TOKEN`。
- 测试用 Telegram 用户 ID。

阶段 9 开始前必须决定：

- 部署平台。
- 是否需要多实例。
- 状态数据的真实来源和写入责任方。
- 会话是否必须跨重启保留。

## 8. 建议执行批次

- 批次 A：阶段 0-2，完成后端与前端工程基线及可测试领域核心。
- 批次 B：阶段 3-5，完成数据库、机器人本地功能和 transcript 回归。
- 批次 C：阶段 6-7，完成管理 API 和轻量 Vue 管理前端。
- 批次 D：阶段 8，完成 Telegram 与管理端联动真机验收。
- 批次 E：阶段 9，按明确部署目标生产化。

每个批次保持独立提交。提交只包含本批次目标文件，避免把凭据、运行日志或无关本地文件纳入版本记录。
