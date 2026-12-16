#!/bin/sh
set -eu
cd "$(dirname "$0")"

# DevBox 由 uv 准备环境，镜像已包含构建好的虚拟环境。
if command -v uv >/dev/null 2>&1; then
    uv sync --frozen --inexact --extra mcp
fi
if [ -d .venv/bin ]; then
    export PATH="$PWD/.venv/bin:$PATH"
fi

export APP_ENV="${APP_ENV:-prod}"
export SERVER_ALLOW_HEADER_IDENTITY="${SERVER_ALLOW_HEADER_IDENTITY:-false}"
export SERVER_CORS_ORIGINS="${SERVER_CORS_ORIGINS-}"
mkdir -p "${DATA_DIR:-./data}"
if [ ! -f web/dist/index.html ] || [ ! -d web/dist/assets ]; then
    npm --prefix web ci --include=dev
    npm --prefix web run build
fi

# 单实例默认初始化空卷。Compose 由独立迁移服务先执行。
if [ "${AUTO_MIGRATE:-true}" = true ] && [ "${CHECKPOINT_BACKEND:-sqlite}" != memory ]; then
    alembic upgrade head
fi
if [ -f .env ]; then
    set -- --env-file .env
else
    set --
fi
exec uvicorn server.app:app --host 0.0.0.0 --port 8000 --workers 1 "$@"
