# Telegram 测试验收记录

状态：等待独立 BotFather 测试机器人凭据。

## 已完成的本地验收

- `uv run pytest`：40 个后端测试通过，总语句覆盖率 92%；包含完整 transcript 快照、会话 TTL、全部 limited 按钮边界、管理员权限、Token 加密与 polling 替换、内容长度及占位符保护。
- `uv run ruff check .`：通过。
- `uv run python -m app.main --check`：通过，明确报告 token 未配置且不输出值。
- `pnpm typecheck`、`pnpm lint`、`pnpm test`、`pnpm test:e2e`、`pnpm build`：通过；2 个 Vitest 测试和 8 个隔离 Playwright 流程通过。
- 真实前后端 Playwright 联调：登录、保存服务端草稿、发布版本和刷新内容通过。
- 响应式视觉检查：1440px 桌面与 390px 移动截图无控件重叠或页面横向溢出。
- Alembic：在临时 SQLite 数据库实际执行 `upgrade head` 和 `downgrade base` 通过。
- API 健康检查：`GET /health` 返回 `status=ok`；OpenAPI 当前包含 23 个路径，包含管理员管理接口。
- Bot Token 管理：管理端只写输入、后端在线校验、加密落库、保存后 polling 替换、清除和服务重启恢复均有自动化覆盖；真实 Telegram 启动等待独立测试 Token。
- 文案生效：真实前后端联调已验证草稿保存、发布版本、页面刷新后仍读取新文案；机器人新会话读取最新发布版本，旧会话保持原版本按钮路由。
- 管理端开发页：`http://127.0.0.1:5173/` 可访问；API 验证端口为 `8010`（本机 `8000` 已被其他进程占用）。

## 待真机记录

使用独立、明确标注为非官方的 bot，逐项验证 `/start`、所有当前实现按钮、键盘移除、重复 `/start`、UTC 时间、状态编辑联动和日志脱敏。报告只记录测试日期、bot username、代码版本和结果，不记录 token、手机号、Telegram session 或 API hash。
