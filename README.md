# Telegram Account Status Assistant

Independent, unofficial Telegram account-status assistant with a FastAPI management API and lightweight Vue console. It does not query Telegram enforcement directly and must not be presented as Telegram's official `@SpamBot`.

The console manages Telegram test-user restrictions, every reply and button label, content drafts/releases/rollback, administrators, audit logs, runtime settings, and evidence boundaries. Stable keys remain immutable while display copy is versioned.

中文操作、内容发布、附件配置和服务器维护说明见 [`docs/user-guide.zh-CN.md`](docs/user-guide.zh-CN.md)。

## Local development

Backend:

```bash
cd backend
uv sync --python 3.12
ADMIN_PASSWORD='choose-a-local-password' uv run uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Management console:

```bash
cd admin-web
pnpm install
pnpm dev
```

Open `http://127.0.0.1:5173/`. The Vite proxy uses `http://127.0.0.1:8010` by default; override it with `SPAMBOT_API_URL`.

Telegram polling is managed from `系统设置`: enter a separate BotFather test token and click `保存并应用`. The API validates the token with Telegram, stores only an encrypted value, starts polling immediately, and restores polling after an API process restart. Existing tokens are never returned to the browser.

Set a stable, private `APP_SECRET_KEY` before saving a token. Changing that key makes the stored token undecryptable. `BOT_TOKEN` remains an optional environment fallback for migration and CLI use.

Never place tokens, `APP_SECRET_KEY`, phone numbers, Telegram sessions, API hashes, or real passwords in tracked files.

## Checks

```bash
cd backend && uv run ruff check . && uv run pytest && uv run python -m app.main --check
cd admin-web && pnpm typecheck && pnpm lint && pnpm test && pnpm test:e2e && pnpm build
```

Behavioral evidence and outstanding live acceptance are documented in `docs/parity-matrix.md` and `docs/telegram-acceptance-report.md`.

## One-click deployment

Requirements: Docker with the Compose plugin, Git, `curl`, and `openssl` for the first deployment.

```bash
git clone https://github.com/cnshiyi/spambot.git
cd spambot
./scripts/deploy.sh
```

The first run creates a permission-restricted `.env.deploy`, generates a stable encryption key and administrator password, builds both containers, applies database migrations, and waits for the web health check. The default URL is `http://127.0.0.1:8080`.

Runtime data is preserved outside the containers:

- `data/spambot.sqlite3`: application database, including the encrypted Bot Token.
- `attachments/`: managed reply attachments.
- `.env.deploy`: deployment settings and encryption key; never commit or replace this file after saving a Token.

For HTTPS deployments, place a TLS reverse proxy in front of the service and set `ADMIN_COOKIE_SECURE=true` in `.env.deploy`.

## One-click update

```bash
./scripts/update.sh
```

The updater refuses to overwrite tracked local edits, performs a fast-forward-only pull from the current GitHub branch, rebuilds changed images, applies migrations, and runs the same health check. It preserves `.env.deploy`, the database, and attachments.
