#!/usr/bin/env sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_DIR"

command -v git >/dev/null 2>&1 || { echo "错误：未安装 Git。" >&2; exit 1; }
[ -d .git ] || { echo "错误：当前目录不是 Git 仓库。" >&2; exit 1; }

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "错误：存在未提交的已跟踪文件修改，已停止更新。" >&2
    exit 1
fi

BRANCH=$(git branch --show-current)
[ -n "$BRANCH" ] || { echo "错误：当前处于 detached HEAD。" >&2; exit 1; }
git fetch origin "$BRANCH"
git merge --ff-only "origin/$BRANCH"
exec "$PROJECT_DIR/scripts/deploy.sh"
