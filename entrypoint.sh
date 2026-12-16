#!/bin/sh
set -eu
cd "$(dirname "$0")"

DATA_DIR=${DATA_DIR:-./data}
mkdir -p "$DATA_DIR"
if [ "$(id -u)" = 0 ] && [ "${TRAVEL_DOCKER:-}" = 1 ]; then
    # 只允许对独立数据目录调整权限，拒绝系统目录和应用根目录。
    target=$(realpath "$DATA_DIR")
    case "$target" in
        /|/app|/usr|/etc|/var|/home|/root|/tmp|"$PWD") exit 1 ;;
    esac
    chown -hR 10001:10001 "$target"
    exec gosu 10001:10001 /app/entrypoint.sh "$@"
fi
if [ "$#" -gt 0 ]; then
    exec "$@"
fi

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
