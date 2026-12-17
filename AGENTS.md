# travel-demo（「智游」）项目代理规则

## 项目事实

- 定位：基于 `lk-agent-runtime` 轻量自研图编排内核构建的 AI 个性化旅行规划 H5 示范应用。
- 技术栈：
  - 后端：Python 3.11+（`uv`）、`openai`（`AsyncOpenAI`）、`pydantic` v2 / `pydantic-settings`、`fastapi` + `uvicorn`、`sqlalchemy[asyncio]` + `aiosqlite` + `alembic`、`pyyaml` + `jinja2` + `rich`；可选重依赖按 `[project.optional-dependencies]` 隔离（`mcp`、`memory`、`postgres`、`tracing`、`dev`）。
  - 前端（`web/`）：React 19、TypeScript 5.7、Vite 6、Tailwind CSS 3、`lucide-react`、`react-markdown`、`remark-gfm`。
- 入口与主要目录：CLI 入口 `cli.py`、FastAPI 服务与同源托管入口 `server/app.py`、移动端 H5 前端 `web/`、全局配置 `config/settings.py`、自研图编排内核 `core/`、智游业务层 `domain/`、可插拔扩展层 `extensions/`（`mcp` / `skills` / `memory`）、数据库迁移 `alembic/`、容器入口 `Dockerfile` + `entrypoint.sh`、单元测试 `tests/`。
- 权威文档与契约：应用总览与部署指南 `README.md`、面向代理的架构索引 `.agents/repowiki.md`、HTTP/SSE 契约 `.agents/docs/API.md`（运行时 Swagger/OpenAPI 位于 `/openapi.json`）、数据存储与迁移 `.agents/docs/DATABASE.md`。

## 常用命令

- 后端依赖：`uv sync` / `uv sync --extra dev`（可选扩展：`uv sync --extra <mcp|memory|postgres|tracing>`）
- 数据库迁移与校验：`uv run alembic upgrade head` / `uv run alembic check`
- 本地 CLI 调试（Mock / 实时）：`uv run python cli.py --mock` / `uv run python cli.py`
- 本地启动后端：`uv run uvicorn server.app:app --host 127.0.0.1 --port 8000 --reload`
- 后端测试与 Lint：`uv run pytest -v` / `uv run ruff check .`
- 前端依赖与构建：`npm --prefix web ci` / `npm --prefix web run build`
- 前端开发联调（注意 `web/vite.config.ts` 代理默认指向 `18000`，连接默认 `8000` 后端需覆盖）：
  - Bash：`VITE_API_TARGET=http://127.0.0.1:8000 npm --prefix web run dev`
  - PowerShell：`$env:VITE_API_TARGET="http://127.0.0.1:8000"; npm --prefix web run dev`
- 容器编排校验：`docker compose --profile infra config`（更多快捷命令见 `Makefile`，Windows 如未安装 `make` 直接使用上述命令）

## 最小上下文

- 先读取目标文件、直接调用处、关联测试与对应规则文件。
- 跨模块、图编排、接口、扩展隔离、前端渲染或容器架构变更前读取 `.agents/repowiki.md`（及 `README.md`）。
- 涉及 HTTP/SSE 接口字段、CORS 与错误码查阅 `.agents/docs/API.md`；涉及表结构、`DATA_DIR`、Checkpoint 或迁移查阅 `.agents/docs/DATABASE.md`。
- 保留现有未提交改动，只修改任务范围内文件；绝不向代码或文档写入真实密钥、Sealos 私有域名、阿里云账号或 ACR 密码。

## 规则路由

- 修改 `core/**`、`config/**`、`domain/**`、`cli.py` 或 `tests/**` 时：读取 `.agents/rules/python-agent-runtime.md`。
- 修改 `extensions/**` 时：读取 `.agents/rules/extensions-plugins.md`。
- 修改 `server/**` 或 `core/events.py` 时：读取 `.agents/rules/api-contract.md`。
- 修改 `core/checkpoint.py` 或 `alembic/**` 时：读取 `.agents/rules/database-migrations.md`。
- 修改 `web/**` 时：读取 `.agents/rules/react-frontend.md`。

## 交付与验证

- 审查本次差异的范围、依赖方向（`core/` 零反向依赖）、权限边界、接口影响与回归风险。
- 运行与改动直接相关的最小检查（后端 `pytest`/`ruff`/`alembic check`，前端 `npm --prefix web run build`）；跨层变更运行全量校验。
- 最终说明实际变更、已执行的验证命令及未验证风险。
