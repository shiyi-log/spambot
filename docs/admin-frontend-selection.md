# 管理前端技术方案

## 1. 选型结论

不采用 Vue Vben Admin 或其他完整后台模板。管理端使用轻量独立工程：

- Vue 3
- Vite
- TypeScript
- Element Plus
- Vue Router
- Pinia
- TanStack Vue Query
- Axios
- Playwright
- pnpm

项目位于 `admin-web/`。不复制 `/Users/a399/Desktop/data/vue-shop-admin` 的业务代码、路由或配置。

## 2. 选择理由

- 管理端只有约 9 个页面，完整后台模板的 monorepo、主题平台和示例模块超出需求。
- Element Plus 已提供表格、表单、日期、抽屉、对话框和反馈组件。
- Router、Pinia 和 Vue Query 足以覆盖权限路由、本地会话状态与服务端数据缓存。
- 依赖更少，安装、构建、安全升级和排障更直接。
- 页面与 API 契约都由本项目控制，不承担上游模板升级适配成本。

## 3. 工程结构

```text
admin-web/
├── src/
│   ├── api/                 # API client 与生成/集中维护的类型
│   ├── components/          # 复用两次以上的业务组件
│   ├── layouts/             # 登录与工作区布局
│   ├── router/              # 路由和权限守卫
│   ├── stores/              # 管理员会话和少量客户端状态
│   ├── views/               # 页面
│   ├── App.vue
│   └── main.ts
├── tests/e2e/
├── index.html
├── package.json
└── vite.config.ts
```

服务端数据使用 Vue Query，不重复写入 Pinia。Pinia 只保存当前管理员、权限和界面必要状态。

## 4. 页面与路由

```text
/login
/workspace/overview
/workspace/telegram-users
/workspace/telegram-users/:id
/workspace/conversations
/workspace/content
/workspace/parity
/workspace/audit-logs
/workspace/settings
```

导航顺序：概览 → Telegram 用户 → 对话记录 → 文案与按钮 → 证据矩阵 → 审计日志 → 系统设置。

## 5. 页面要求

### 概览

- 机器人运行状态、最后心跳和配置完整性。
- 用户总数、当前受限数、24 小时会话数和错误数。
- 最近状态变更和错误，不添加无业务意义的装饰图表。

### Telegram 用户

- 表格列：Telegram user ID、显示名、状态、限制截止时间、更新时间、版本。
- 支持关键词、状态和截止时间筛选。
- 编辑抽屉包含状态、UTC 截止时间、内部原因及最终回复预览。

### 对话记录

- 展示时间、用户 ID、from/to state、输入类型、模板 key、结果和 trace ID。
- 默认不展示或存储用户原始消息正文。

### 文案与按钮

- 所有回复和按钮显示文案均可编辑。
- 同时展示只读采集基线、证据等级、稳定内部 key 和触发目标。
- 支持草稿、差异预览、发布、版本历史、回滚和恢复采集基线。
- 实时预览 Telegram 消息和 Reply Keyboard 二维布局。

### 证据矩阵

- 展示 current state、input、reply key、keyboard、evidence 和来源消息 ID。
- 证据数据只读，文案修改统一进入内容管理页面。

### 审计日志与设置

- 审计日志只读且不能从 UI 删除。
- 敏感配置只显示已配置/未配置，Bot token 没有读取接口。
- 运行操作需要 admin 权限和二次确认。

## 6. 认证与权限

- 后端是权限最终裁决者，前端路由和按钮隐藏只改善体验。
- 角色为 `viewer`、`operator`、`admin`，文案发布可后续拆出 `content_publisher`。
- 浏览器使用 HttpOnly、Secure、SameSite Cookie，并对写请求启用 CSRF。
- 登录失败限速，管理员会话设置空闲超时。

## 7. 设计约束

- 采用紧凑工作台布局，不制作落地页、英雄区或装饰性卡片墙。
- 页面以表格、筛选器、抽屉、表单和明确状态提示为主。
- 图标优先使用 Element Plus Icons；陌生图标提供 tooltip。
- 固定工具栏、表格操作列和预览区域尺寸，避免动态内容导致布局跳动。
- 桌面 1440px 和移动 390px 均不得出现文字、按钮或表格操作重叠。

## 8. 验收

- 登录、退出、会话过期和 403 状态完整。
- 用户筛选、分页、查看、编辑及 409 版本冲突提示可用。
- 全部回复和按钮文案都有编辑入口，发布和回滚生成审计日志。
- 修改按钮后旧会话继续工作，新会话使用新内容版本。
- 敏感配置不进入 HTML、网络响应、前端 store 或日志。
- Playwright 覆盖登录、状态编辑、权限拒绝、内容发布、回滚和审计查询。
