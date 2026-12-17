# travel-demo（「智游」）架构 Wiki

> 根目录 [README.md](../README.md) 面向开发者提供应用定位、本地联调与 Sealos/Docker 部署指南；本文档提供面向代理的精简全栈架构索引、依赖边界与运行时风险提示。

## 1. 项目定位与运行时

- **定位**：基于 `lk-agent-runtime` 轻量自研图编排内核构建的 **AI 个性化旅行规划 H5 示范应用（「智游」）**，不依赖 LangGraph / LangChain / CrewAI。
- **全栈技术栈**：
  - 后端：Python 3.11+（`uv` 管理，`package = false` 应用模式）、`openai`（`AsyncOpenAI`）、`pydantic` v2 / `pydantic-settings`、`fastapi` / `uvicorn`、`sqlalchemy[asyncio]` + `aiosqlite` + `alembic`、`pyyaml` + `jinja2` + `rich`。
  - 前端（`web/`）：React 19、TypeScript 5.7、Vite 6、Tailwind CSS 3、`lucide-react`、`react-markdown`（`^10.1.0`）、`remark-gfm`（`^4.0.1`）。
- **运行入口**：移动端 H5 单页应用（开发期 Vite `5173`，生产期构建至 `web/dist` 由 FastAPI 同源托管）、HTTP/SSE 网关 `server/app.py`（ASGI `server.app:app`）、本地调试终端 `cli.py`、三阶段容器镜像 `Dockerfile` + 统一启动入口 `entrypoint.sh`，以及按需 Profile 编排 `docker-compose.yml`（默认 `migrate` + `app`，可选 `--profile infra` 含 Postgres + Redis）。

## 2. 全栈架构与源码分层

```text
web/ (React H5) ──(同源托管 / REST+SSE)──▶ server/ (FastAPI) & cli.py
                                                  │
                                                  ▼
                                        domain/ (智游旅行业务)
                                                  │
                                                  ▼
                                         core/ (自研稳定内核) ◀── extensions/ (mcp / skills / memory)
                                                  │
                                                  ▼
                                        config/ (.env / DATA_DIR)
```

- `core/`：继承自 `lk-agent-runtime` 的稳定极简底座，**严禁导入 `domain/` 或 `extensions/` 模块**。
- `extensions/`：完全可插拔扩展层（本仓保留 `mcp`、`skills`、`memory`），通过 `extensions/loader.py` 按 `.env` 的 `ENABLED_EXTENSIONS` 延迟加载；删除任意扩展子目录绝不能导致 `core/`、`cli.py` 或 `server/app.py` 报 `ImportError`。
- `domain/`：智游业务提示词、高德只读旅行工具与 Mock 兜底、静态 SOP 与双节点业务图；业务规则改动优先收敛在此层，同时完整应用可按需同步演进 `web/` 前端、`server/` 服务层与容器部署配置。
- `web/`：移动端 H5 表现层，仅通过 `web/src/api/chatStream.ts` 消费 `server/` 的 SSE 与 `/cancel` 契约，不耦合后端内部实现。

## 3. 模块与核心路径

| 模块 | 文件/目录 | 职责 |
| :--- | :--- | :--- |
| 移动端 H5 前端 | `web/src/App.tsx`, `web/src/api/chatStream.ts`, `web/src/components/`, `web/src/utils/` | 极简杂志风欢迎页、思考与高德查询轨迹（`ThinkingTrace.tsx` / `traceMapper.ts`）、双模式行程渲染（`ItineraryRenderer.tsx` 杂志卡片 + `react-markdown`/`remark-gfm` GFM 降级）、偏好设置与流式暂停/无损续跑交互 |
| 全局配置 | `config/settings.py` | 加载 `.env`，管理 LLM、引擎、`DATA_DIR` 统一存储与异步数据库 URL 规范化、CORS、鉴权头开关、可观测性与 `ENABLED_EXTENSIONS` |
| 图编排与事件 | `core/engine.py`, `core/events.py`, `core/context.py` | 自研 `StateGraph`/`GraphEngine`、`before_run`/`after_run` 钩子、步级 Checkpoint、显式取消与 `paused` 无损续跑、`max_steps` 无工具熔断、HITL 审批暂停/恢复、不可变 `RuntimeContext` 与 SSE `AgentEvent` |
| 工具与 LLM | `core/registry.py`, `core/llm.py`, `core/prompts.py` | 双重 RBAC 与自动隐藏 `ctx`、`register_dynamic_tool`、`AsyncOpenAI` 流式与可插拔 Mock 后端、YAML+Jinja2 热重载 |
| 持久化与追踪 | `core/checkpoint.py`, `core/observability.py` | 异步 SQLAlchemy Checkpoint/审批存储、`TRACING_ENABLED=false` 退化为本地结构化日志 |
| 服务与中间件 | `server/app.py`, `server/dependencies.py`, `server/middleware.py`, `server/chat.py`, `server/resume.py` | FastAPI 应用工厂（含 `web/dist` 同源托管与 SPA 404 回退、条件挂载纯 ASGI `CORSMiddleware`）、纯 ASGI 同会话并发锁与在途取消管理器、SSE 对话/主动暂停/续跑与审批恢复 |
| 扩展加载与插件 | `extensions/loader.py`, `extensions/{mcp,skills,memory}/` | 动态生命周期加载、高德等外部 MCP 桥接（生产推荐 `stdio` 预装 `mcp-amap`）、渐进式技能与长期记忆 |
| 智游旅行领域 | `domain/graphs/travel_graph.py`, `domain/tools/amap_tools.py`, `domain/prompts/assistant.yaml`, `domain/skills/travel_planning_sop/SKILL.md`, `domain/mock_llm.py` | 五维画像解析 + 主推理双节点图、4 个高德只读工具（`guest/user/admin` 放行，无 Key/Mock 自动兜底，真 MCP 启动同名覆盖）、规划 SOP 与多城市流式 Mock |
| 数据库迁移 | `alembic.ini`, `alembic/env.py`, `alembic/versions/` | 关系型 Checkpoint 与审批表版本迁移（详见 `.agents/docs/DATABASE.md`） |
| 容器与部署入口 | `Dockerfile`, `entrypoint.sh`, `docker-compose.yml`, `.github/workflows/ci.yml` | 三阶段镜像（`web` + `uv` `EXTRAS=mcp` + 预装 `@amap/amap-maps-mcp-server@0.0.8` 与 `gosu`）、`10001:10001` 挂卷权限修复、`DATA_DIR=/app/data`、单实例自动迁移与 CI 构建校验 |

## 4. 数据、接口与鉴权边界

- **信任边界**：`RuntimeContext` 仅由 `cli.py` 或 `server/dependencies.py` 构造，默认最低权限（`local_guest` / `guest`）；工具 JSON Schema 自动剔除 `ctx`，执行前再次校验 RBAC 并由内核强制注入 `ctx`。
- **请求头身份开关差异**：`config/settings.py` 代码默认 `server_allow_header_identity=True`，但 `.env.example`、`Dockerfile`、`entrypoint.sh` 均显式默认 `false`；生产必须保持 `false`（关闭时服务端忽略前端「偏好设置」传来的 `X-User-Id`，统一归属默认访客）。
- **HTTP/SSE 接口与错误码**：唯一文档来源见 `.agents/docs/API.md` 与 FastAPI 运行时 `/openapi.json`（注：`GET /health` 的 `service` 字段当前代码返回 `"lk-agent-runtime"`）。
- **统一数据目录与数据库归属**：`DATA_DIR`（本地默认 `./data`，镜像内 `/app/data`）统一收口核心 Checkpoint 与扩展独立 SQLite（显式 `DATABASE_URL` / `SKILLS_DYNAMIC_DB_PATH` / `MEMORY_DB_PATH` 优先覆盖）；关系型表结构与迁移规范见 `.agents/docs/DATABASE.md`。

## 5. 异步、流式、容器与第三方边界

- **单副本 / 单 worker 约束**：`InMemorySessionLockManager` 与 `InMemorySessionCancelManager` 依赖进程内内存状态；Sealos（推荐 `1C 1G`）与单容器部署必须固定 **1 副本、1 worker**，禁止在未切换分布式锁/取消总线前水平扩容。
- **SSE 流式与并发锁**：`server/middleware.py` 采用纯 ASGI 中间件（非 `BaseHTTPMiddleware`），不缓冲 SSE 块，并贯穿整个 `StreamingResponse` 生命周期持锁，冲突返回 `409`；`POST /api/v1/sessions/{session_id}/cancel` 绕过写锁以确保暂停信号即时送达。
- **容器权限与迁移分流**：`entrypoint.sh` 在 `TRAVEL_DOCKER=1` 且 root 启动时校验 `DATA_DIR` 非系统/应用根目录后执行 `chown -hR 10001:10001` 并以 `gosu 10001:10001` 降权运行；单实例默认 `AUTO_MIGRATE=true` 初始化空卷，Compose 强制 `AUTO_MIGRATE="false"` 交由 `migrate` 服务执行。
- **旁路异步任务**：`extensions/memory` 的 `after_run` 通过 `asyncio.create_task` + `asyncio.to_thread` 非阻塞执行记忆抽取与落盘，并在 `shutdown()` 时 `flush_pending_tasks()`。
- **可选重依赖与前端代理**：`mcp`、`asyncpg`、`redis`、`opentelemetry-*` 全部置于 `[project.optional-dependencies]` 并延迟导入，缺失时安全降级或跳过；前端本地 `web/vite.config.ts` 默认代理 `VITE_API_TARGET=http://127.0.0.1:18000`（与后端默认 `8000` 不同，联调时需显式指定）。
