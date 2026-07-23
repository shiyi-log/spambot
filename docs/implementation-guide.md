# Telegram 账号状态助手实现说明

## 1. 推荐技术方案

当前项目尚未选定框架。Python 方案推荐：

- Python 3.12
- aiogram 3.x
- FastAPI（管理 API 与健康检查）
- pydantic-settings
- SQLAlchemy 2.x + Alembic
- SQLite（本地开发）/ PostgreSQL（部署）
- pytest + pytest-asyncio
- Vue 3 + Vite + TypeScript + Element Plus + pnpm（管理前端）
- Vue Router + Pinia + TanStack Vue Query

如果后续选择 TypeScript，应保持本文的接口和状态机不变，Telegram 框架可替换为 grammY 或 Telegraf。

## 2. 模块边界

```text
spambot/
├── backend/
│   └── app/
│   ├── main.py                 # 启动与依赖组装
│   ├── config.py               # 环境配置
│   ├── api/                    # FastAPI 管理 API
│   ├── auth/                   # 管理员认证与 RBAC
│   ├── handlers/
│   │   └── status.py           # /start 与按钮输入
│   ├── keyboards/
│   │   └── status.py           # ReplyKeyboardMarkup
│   ├── messages/
│   │   └── en.py               # 精确英文常量
│   ├── domain/
│   │   ├── states.py           # ConversationState / RestrictionStatus
│   │   └── transitions.py      # 纯状态转换
│   ├── providers/
│   │   └── restriction.py      # 状态提供器协议与实现
│   └── storage/
│       └── conversation.py     # 会话状态存储
│   ├── models/                 # 用户状态、管理员、审计日志
│   └── migrations/             # Alembic
├── admin-web/                  # 轻量 Vue 管理端
│   ├── src/
│   └── tests/e2e/
└── backend/tests/
    ├── test_transitions.py
    ├── test_keyboards.py
    └── test_status_flow.py
```

## 3. 核心接口

状态提供器应与 Telegram handler 解耦：

```python
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class RestrictionKind(StrEnum):
    UNRESTRICTED = "unrestricted"
    LIMITED_UNTIL = "limited_until"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class RestrictionStatus:
    kind: RestrictionKind
    limited_until: datetime | None = None


class RestrictionStatusProvider(Protocol):
    async def get_status(self, telegram_user_id: int) -> RestrictionStatus: ...
```

首个开发实现同时提供数据库 provider 和 fixture provider。管理前端写入数据库状态；自动化测试可切换 fixture provider，不修改消息状态机。

## 4. Handler 处理顺序

1. `/start`：清空当前会话状态，查询 provider，进入对应首页。
2. 精确匹配当前状态允许的按钮文字。
3. 执行纯状态转换并发送相应消息/键盘。
4. 其他文本进入回退处理，移除键盘。

不要把所有按钮注册为全局 handler，否则旧键盘文字可能在错误状态触发不正确分支。

## 5. 键盘实现要求

- 使用 `ReplyKeyboardMarkup`，不是 Inline Keyboard。
- 设置 `resize_keyboard=True`。
- 终态使用 `ReplyKeyboardRemove`。
- 不依赖客户端持续保留旧键盘；服务端始终验证会话状态。
- 按钮文字应从同一消息资源模块导入，避免 handler 和测试之间出现拼写漂移。

## 6. 状态与持久化

单实例开发环境可使用内存 FSM。用户限制状态、管理员和审计日志从首版开始持久化；生产会话状态可升级为 Redis，并设置过期时间。建议键：

```text
conversation:{bot_id}:{telegram_user_id}
```

建议字段：

- `state`
- `started_at`
- `updated_at`
- `locale`
- `flow_version`

不要在会话状态中保存 bot token、用户 session、API hash 或手机号。

## 7. 时间格式

受限截止时间以带时区的 UTC `datetime` 存储。英文渲染格式：

```text
%-d %b %Y, %H:%M UTC
```

macOS/Linux 可直接使用 `%-d`；若要求跨 Windows，使用显式日期格式化函数，避免依赖平台相关的 `strftime` 标志。

## 8. 未知状态与故障

Provider 返回 `unknown` 或抛出异常时，发送项目自有文案，例如：

```text
I can’t check your account status right now. Please try again later.
```

该文案必须标记为 `project-owned`。日志记录异常类型和 trace ID，不向 Telegram 用户发送堆栈或内部地址。

## 9. 测试策略

单元测试：

- 每个状态 + 输入得到唯一的 next state。
- 精确比较全部英文文案。
- 精确比较键盘二维数组。
- 终态移除键盘。
- `/start` 重置任意旧状态。
- `Yes` / `No` 不写入 restriction provider。

集成测试：

- unrestricted → thanks。
- unrestricted → non-contacts → yes。
- unrestricted → non-contacts → no。
- limited → why reported → tell me more。
- 错误状态发送历史按钮 → generic fallback。
- provider 故障 → project-owned error。

快照验收应输出：输入、回复正文、键盘行、next state 和 evidence level。不要在测试快照中保存真实用户信息或凭据。

## 10. 配置

最低配置项：

```dotenv
BOT_TOKEN=
STATUS_PROVIDER=fixture
CONVERSATION_STORAGE=memory
LOG_LEVEL=INFO
DEFAULT_LOCALE=en
```

`.env` 必须加入 `.gitignore`，仓库仅提交 `.env.example`。启动日志只能确认配置是否存在，不能打印 token 内容。

日常运行由管理端系统设置保存 Bot Token。后端使用稳定的 `APP_SECRET_KEY` 派生加密密钥，数据库只保存密文；读取接口只返回是否配置和机器人 username。保存新 Token 时先调用 Telegram `getMe` 校验，成功后替换 polling 任务；FastAPI 重启时自动解密并恢复。`BOT_TOKEN` 环境变量仅作为迁移兼容后备来源。

## 11. 实施顺序

1. 初始化 backend Python 工程、轻量 admin-web Vue 工程和根级开发命令。
2. 固化消息常量、状态枚举与键盘。
3. 实现纯 transitions 并完成单元测试。
4. 实现数据库模型、迁移、数据库/fixture status provider 和审计日志。
5. 接入 aiogram handlers 和 FSM。
6. 实现 FastAPI 管理认证、RBAC 和资源 API。
7. 实现轻量 Vue 管理页面并完成前后端契约测试。
8. 完成 transcript 与管理工作流集成测试。
9. 创建独立 BotFather 测试机器人并配置非官方身份说明。
10. 在测试账号和管理前端逐分支验收。

## 12. 证据来源

原始采集记录位于：

`/Users/a399/Desktop/data/shop/docs/telegram-spambot-transcript.md`

截至 2026-07-23，该记录包含 68 条消息、当前可用按钮的实际触发结果以及历史受限状态分支。实现时以项目技能中的状态机作为精简合同，需要核对消息 ID 或原始英文时再读取原始记录。

## 13. 管理 API

管理 API 使用 `/api/admin/v1` 前缀，OpenAPI 是前后端契约源。最低资源：

```text
POST   /auth/login
POST   /auth/logout
GET    /auth/me
GET    /overview
GET    /telegram-users
GET    /telegram-users/{id}
PUT    /telegram-users/{id}/restriction
GET    /conversations
GET    /content
GET    /content/{key}
PUT    /content/{key}/draft
POST   /content/preview
POST   /content/publish
GET    /content/versions
POST   /content/versions/{version}/rollback
GET    /parity-matrix
GET    /audit-logs
GET    /settings
PUT    /settings
GET    /runtime/status
POST   /runtime/reload
```

写接口要求：

- Cookie Session 或短期 access token；浏览器场景优先 HttpOnly、Secure、SameSite Cookie。
- CSRF 防护、RBAC、请求体校验和乐观锁版本号。
- 成功和失败的敏感操作均写审计日志。
- 响应不返回 token、session、API hash、密码哈希或完整异常。

## 14. 数据模型

最低数据表：

- `admin_users`：管理员、密码哈希、角色、启用状态、最后登录。
- `telegram_user_restrictions`：Telegram user ID、状态、截止时间、内部原因、版本号。
- `conversation_events`：状态转换元数据、模板 key、结果和 trace ID；正文默认不入库。
- `content_items`：稳定 message/button key、类型、状态、语言、采集基线和证据等级。
- `content_versions`：草稿/已发布版本、回复文案、按钮显示文案、布局、创建者和发布时间。
- `content_publications`：当前发布版本、前一版本、发布者和回滚关联。
- `audit_logs`：管理员、动作、对象、变更摘要、IP/UA 摘要、时间和 trace ID。
- `system_settings`：非敏感运行设置；敏感值仅存外部密钥系统引用。

## 15. 前端工程规则

- 使用 `create-vue`/Vite 初始化独立 `admin-web`，不要复制 shop 项目的业务页面和配置。
- 只引入 Router、Pinia、TanStack Vue Query、Element Plus 和明确需要的工具库。
- 自建最小登录、权限、侧栏、顶部栏、表格和表单布局，不引入多应用工作区或动态主题平台。
- 页面以表格、筛选器、抽屉和模态框为主；不使用营销式大标题或装饰性卡片堆叠。
- API 类型从 OpenAPI 生成或集中定义，禁止页面内散落手写响应结构。
- 日期在表单中明确显示 UTC/本地时区，服务端统一保存 UTC。
- 状态修改必须二次确认，并展示将发送给用户的文案预览。

## 16. 动态文案与按钮路由

状态机使用稳定 `message_key`、`button_key` 和 `transition_key`。数据库按钮版本保存 `button_key`、`display_text`、`locale`、`row_index` 和 `column_index`。

Reply Keyboard 发出可编辑的 `display_text`；收到文本后按以下组合解析：

```text
content_version + conversation_state + locale + normalized_display_text
```

解析为稳定 `button_key` 后再执行状态转换，禁止在 handler 中用可编辑文字作为永久身份。

会话开始时保存当前 `content_version`。发布后新会话使用新版本，进行中会话继续按旧版本解析；旧版本至少保留到最长会话 TTL 之后。

发布必须在单个事务中完成，并校验按钮唯一性、保留命令、文本长度、占位符、键盘行列和所有状态必需内容。失败时不得切换当前发布版本。

## 17. 回复附件路径

每条 `message` 类型内容可以配置一个可选附件路径；按钮不支持附件。附件路径与文案一起进入草稿、预览、发布版本和回滚，发布后仅对新会话生效。

- 默认附件目录为项目根目录的 `attachments/`，可用 `ATTACHMENTS_ROOT` 调整。
- 管理端只填写相对于附件目录的路径，例如 `welcome.pdf` 或 `images/status.png`。
- 服务端拒绝绝对路径、包含 `..` 的路径、按钮附件以及不存在的文件。
- 文案不超过 Telegram 附件说明限制时，机器人将附件、caption 和 Reply Keyboard 合并为一条消息；超过限制时自动拆为附件和文字两条消息。
- 文件发布后如果被移除，机器人记录不含消息正文的警告并继续发送文字回复。
