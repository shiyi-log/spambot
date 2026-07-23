#!/usr/bin/env sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENV_FILE="$PROJECT_DIR/.env.deploy"

command -v docker >/dev/null 2>&1 || { echo "错误：未安装 Docker。" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "错误：Docker Compose 不可用。" >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "错误：未安装 curl，无法执行部署健康检查。" >&2; exit 1; }

if [ ! -f "$ENV_FILE" ]; then
    command -v openssl >/dev/null 2>&1 || { echo "错误：首次部署需要 openssl 生成安全密钥。" >&2; exit 1; }
    ADMIN_PASSWORD=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-24)
    APP_SECRET_KEY=$(openssl rand -hex 32)
    umask 077
    {
        echo "APP_PORT=8080"
        echo "ADMIN_USERNAME=admin"
        echo "ADMIN_PASSWORD=$ADMIN_PASSWORD"
        echo "APP_SECRET_KEY=$APP_SECRET_KEY"
        echo "ADMIN_COOKIE_SECURE=false"
        echo "LOG_LEVEL=INFO"
    } > "$ENV_FILE"
    echo "已生成 .env.deploy。初始管理员：admin"
    echo "初始密码：$ADMIN_PASSWORD"
    echo "请立即记录密码；后续脚本不会再次显示。"
fi

mkdir -p "$PROJECT_DIR/data" "$PROJECT_DIR/attachments"
cd "$PROJECT_DIR"
docker compose --env-file "$ENV_FILE" up -d --build --remove-orphans

APP_PORT=$(sed -n 's/^APP_PORT=//p' "$ENV_FILE" | tail -n 1)
APP_PORT=${APP_PORT:-8080}
ATTEMPT=0
until curl -fsS "http://127.0.0.1:$APP_PORT/" >/dev/null 2>&1; do
    ATTEMPT=$((ATTEMPT + 1))
    if [ "$ATTEMPT" -ge 30 ]; then
        echo "部署未通过健康检查，请运行：docker compose logs --tail=200" >&2
        exit 1
    fi
    sleep 2
done

echo "部署完成：http://127.0.0.1:$APP_PORT"
