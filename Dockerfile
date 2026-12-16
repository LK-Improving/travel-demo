FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci --include=dev
COPY web/ ./
ARG VITE_API_BASE_URL=""
RUN npm run build

FROM python:3.12-slim-bookworm AS builder
COPY --from=ghcr.io/astral-sh/uv:0.9.16 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
ARG EXTRAS=mcp
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN set -eu; set --; IFS=','; \
    for extra in $EXTRAS; do set -- "$@" --extra "$extra"; done; \
    uv sync --frozen --no-dev "$@"

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:${PATH}" \
    APP_ENV=prod DATA_DIR=/app/data SERVER_ALLOW_HEADER_IDENTITY=false SERVER_CORS_ORIGINS=""
WORKDIR /app
# 与构建阶段使用同一 Debian 版本，保留 stdio MCP 所需的 node、npm 和 npx。
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN apt-get update && apt-get install -y --no-install-recommends gosu \
    && rm -rf /var/lib/apt/lists/*
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install --global --registry=https://registry.npmmirror.com --no-audit --no-fund @amap/amap-maps-mcp-server@0.0.8 \
    && command -v mcp-amap && npm cache clean --force \
    && groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p data logs && chown appuser:appuser data logs
COPY --from=builder /app/.venv ./.venv
COPY --from=web /web/dist ./web/dist
COPY pyproject.toml alembic.ini cli.py ./
COPY alembic ./alembic
COPY config ./config
COPY core ./core
COPY domain ./domain
COPY extensions ./extensions
COPY server ./server
COPY --chmod=755 entrypoint.sh ./entrypoint.sh
RUN command -v gosu && gosu 10001:10001 id
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
ENV TRAVEL_DOCKER=1
ENTRYPOINT ["/app/entrypoint.sh"]
