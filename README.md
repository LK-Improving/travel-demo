# 智游（travel-demo）

基于 `lk-agent-runtime` 轻量自研图编排内核构建的 **AI 个性化旅行规划 H5 示范应用**。  
后端采用 Python 3.11+（`uv`）、`openai`（`AsyncOpenAI`）、`fastapi`、`sqlalchemy` 与 `alembic` 自研极简图引擎（不依赖 LangGraph / LangChain / CrewAI）；前端采用 React 19 + TypeScript + Vite 6 + Tailwind CSS 3 打造移动端极简杂志风交互体验，并由单容器同源托管。

---

## 1. 应用定位与核心能力

- **五维个性化行程编排**：围绕「目的地、出行天数、人均预算、高德实时天气、个人喜好/忌口」，由 `domain/graphs/travel_graph.py` 双节点图（`travel_planner_router` → `travel_agent_executor`）结合 `domain/skills/travel_planning_sop/SKILL.md` 输出每日时间轴与分项预算估算。
- **高德地图 MCP（预装 `mcp-amap`）+ 本地 Mock 兜底**：
  - `domain/tools/amap_tools.py` 内置 4 个高德只读工具（`amap_maps_weather`、`amap_maps_text_search`、`amap_maps_around_search`、`amap_maps_direction`），面向 `guest` / `user` / `admin` 放行；未填 `AMAP_MAPS_API_KEY` 或开启 `LLM_MOCK_MODE=true` 时自动回退内置 Mock 数据，零 Key 即可完整体验全流程。
  - 生产环境推荐通过 `extensions/mcp` 以 `stdio` 模式启动容器内预装的 `mcp-amap`（`@amap/amap-maps-mcp-server@0.0.8`），避免远程 SSE 空闲断连，并在启动时同名接管实时高德查询。
- **移动端极简杂志风 H5（`web/`）**：
  - 实时展示可折叠的「AI 思考与高德查询轨迹」（`ThinkingTrace.tsx`）。
  - 双模式行程渲染（`ItineraryRenderer.tsx`）：标准行程渲染为杂志风每日时间轴与分项预算卡片；当模型输出 Markdown 表格或非标准小标题时，自动切换为 `react-markdown` + `remark-gfm` 安全渲染（启用 `skipHtml`、表格容器局部横向滚动、屏蔽外链裂图，并在解析前修复句末标点与标题粘连）。
- **流式暂停与断点无损续跑**：
  - 生成中途点击「暂停」即调用 `POST /api/v1/sessions/{session_id}/cancel`（不受同会话写锁拦截），引擎在安全断点保存已完成工具结果与已输出前缀、落盘 `paused` Checkpoint 并立即释放会话锁。
  - 支持在暂停态点击「继续生成」原地无缝续写，或输入补充要求（如替换下午点位）增量微调续跑，均不重复调用已完成的高德工具。
- **按需扩展能力**：当前启用 `mcp`（高德地图工具桥接）、`skills`（渐进式披露静态 SOP 与个人动态技能）与 `memory`（ToC 长期个性化偏好召回与异步提取）。

---

## 2. 全栈架构与源码目录

### 2.1 全栈架构总览

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ 移动端 H5 前端 (web/)                                                    │
│ React 19 + TS + Vite 6 + Tailwind 3 + react-markdown / remark-gfm       │
│ 欢迎页 · 思考轨迹 · 双模式行程卡片 · 偏好设置 · 暂停 / 无损续跑          │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ 同源托管 (web/dist) / REST + SSE (/api/v1/*)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ FastAPI 服务层 (server/) & 本地调试终端 (cli.py)                         │
│ 纯 ASGI 同会话并发锁 · 在途取消管理器 · 条件 CORS · SPA 404 回退        │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ 旅行规划业务层 (domain/)                                                 │
│ travel_graph (router -> executor) · amap_tools/Mock · assistant.yaml · SOP │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────┐    ┌────────────────────────────┐
│ 自研图编排内核 (core/)                 │◀───│ 可插拔扩展层 (extensions/)  │
│ StateGraph · 双重 RBAC · Checkpoint   │    │ loader.py 延迟加载          │
│ max_steps 无工具熔断 · 可降级追踪      │    │ mcp · skills · memory       │
└───────────────────┬───────────────────┘    └──────────────┬─────────────┘
                    │                                       │
                    ▼                                       ▼
          全局配置 (config/)                      外部与持久存储
          .env / DATA_DIR                         OpenAI 兼容 LLM
                                                  mcp-amap (stdio 子进程)
                                                  ${DATA_DIR}/*.db / Postgres
```

### 2.2 源码目录一览

```text
travel-demo/
├── README.md                  # 应用定位、全栈架构、本地联调与 Sealos/Docker 部署指南
├── AGENTS.md                  # AI 协同研发规则入口（CLAUDE.md 通过 @AGENTS.md 复用）
├── .agents/                   # 架构索引（repowiki.md）、栈规则（rules/）及 API/DB 契约（docs/）
├── web/                       # 智游移动端 H5 前端（React 19 + Vite 6 + Tailwind + react-markdown）
│   ├── package.json           # 前端依赖与 dev/build/preview 脚本
│   ├── vite.config.ts         # Vite 配置（开发代理 VITE_API_TARGET 默认 127.0.0.1:18000）
│   └── src/                   # api/chatStream.ts、components/、utils/、types/、App.tsx
├── server/                    # FastAPI 服务层（app/dependencies/middleware/chat/resume，同源托管 web/dist）
├── domain/                    # 智游业务层（graphs/travel_graph.py、tools/amap_tools.py、prompts、skills）
├── core/                      # 继承自 lk-agent-runtime 的稳定内核（严禁反向导入 domain/ 或 extensions/）
├── extensions/                # 可插拔扩展层（loader.py + mcp / skills / memory）
├── config/settings.py         # Pydantic Settings 核心运行配置（含 DATA_DIR 与异步数据库 URL 规范化）
├── cli.py                     # 本地交互调试终端（复用引擎事件流，支持 /continue 等命令）
├── alembic/                   # 异步 Alembic 数据库迁移（兼容 SQLite 与 PostgreSQL）
├── tests/                     # 单元测试套件（旅行领域、暂停续跑、扩展隔离与加载）
├── Dockerfile                 # 三阶段构建（web + uv builder + runtime；预装 mcp-amap 与 gosu）
├── entrypoint.sh              # 容器与 DevBox 统一入口（gosu 10001:10001 挂卷修复、按需迁移、单 worker）
├── docker-compose.yml         # 默认 migrate+app 轻量编排 + 可选 --profile infra（Postgres+Redis）
├── Makefile                   # 开发、扩展裁剪、核心隔离验证与 Compose 快捷命令
├── pyproject.toml             # uv 依赖与 optional-dependencies（mcp/memory/postgres/tracing/dev）
└── .env.example               # 环境变量模板（零真实密钥）
```

---

## 3. 与 `lk-agent-runtime` 的关系及核心工程约束

`travel-demo` 是基于 `lk-agent-runtime` 构建的端到端示范应用：核心业务提示词、高德只读工具、静态 SOP 与双节点业务图集中在 `domain/`；同时为了提供完整的移动端产品与云端单容器部署能力，本仓按需叠加了 `web/` H5 前端、`server/` 同源托管与 CORS、通用暂停/续跑链路以及容器安全启动脚本。

在持续迭代中，本仓依然严格遵守 `lk-agent-runtime` 的核心三层解耦与安全边界约束：

- **稳定底座（`core/`）**：状态流转、SSE 事件发射、工具调度、熔断兜底与人工审批均为显式 Python 代码，**严禁 `core/` 反向导入 `domain/` 或 `extensions/` 模块**。
- **可插拔扩展（`extensions/`）**：重依赖全部隔离在 `pyproject.toml` 的 `[project.optional-dependencies]`，由 `extensions/loader.py` 按 `ENABLED_EXTENSIONS` 通过 `importlib` 延迟加载；缺依赖或删除任意扩展子目录均自动降级跳过，**绝不导致 `core/`、`cli.py` 或 `server/app.py` 报 `ImportError` 异常**。
- **双重 RBAC 与信任边界**：
  - `RuntimeContext` 仅由 `cli.py` 或 `server/dependencies.py` 构造，绝不暴露给 LLM，也不允许工具入参覆盖。
  - 工具通过 `@register_tool(roles=[...])` 注册，生成 OpenAI Schema 时自动剔除 `ctx`，在发给 LLM 前过滤（`get_openai_tools`）与执行前强校验（`execute_tool`，同步剥离伪造 `ctx`）做双重拦截；高危写操作支持 `requires_approval=True` 触发人工审批暂停与鉴权恢复。
  - `AgentState` 持久化严禁写入图片或文件的内联 Base64，仅接受轻量 `AttachmentRef`。
- **防死循环与可降级观测**：单轮达到 `max_steps` 立即熔断并发起显式 `tools=None` 兜底总结请求；`TRACING_ENABLED=false` 或可选追踪 SDK 缺失时自动退化为本地结构化日志。

> 详细契约索引：HTTP/SSE 接口与错误码见 [API.md](.agents/docs/API.md)（运行时 Swagger/OpenAPI 位于 `/openapi.json`）；数据库表结构、`DATA_DIR` 与迁移规范见 [DATABASE.md](.agents/docs/DATABASE.md)；面向代理的精简架构索引见 [repowiki.md](.agents/repowiki.md)。

---

## 4. 本地快速启动与联调

### 4.1 环境要求与依赖安装

- 后端：Python 3.11+（推荐 3.12）与 `uv`
- 前端（如需开发或重新构建 H5）：Node.js 22+ 与 `npm`

```bash
# 1. 安装核心依赖 + 开发测试依赖
uv sync --extra dev

# 2. 按需安装扩展可选依赖（本仓支持：mcp / memory / postgres / tracing）
uv sync --extra mcp

# 3. 安装前端依赖
npm --prefix web ci
```

### 4.2 配置环境变量

```bash
cp .env.example .env
# PowerShell: Copy-Item .env.example .env
```

关键环境变量说明（完整列表见 [.env.example](.env.example)）：

| 变量 | 默认值 / 推荐值 | 说明 |
| :--- | :--- | :--- |
| `LLM_MOCK_MODE` | `false`（零 Key 联调设为 `true`） | 为 `true` 时使用内置确定性流式 Mock LLM，同时高德工具自动走 Mock 兜底 |
| `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` | 占位符 | 接入 OpenAI 兼容模型（OpenAI / DeepSeek / Qwen / OpenRouter / vLLM）时填写 |
| `ENABLED_EXTENSIONS` | `mcp,skills,memory` | 逗号分隔的启用扩展；留空不加载任何扩展 |
| `AMAP_MAPS_API_KEY` | 空 | 填入高德地图 Web 服务 Key 后可查真实天气/POI；留空则自动使用内置 Mock 数据 |
| `MCP_SERVERS_CONFIG` | 空 | 高德官方 MCP JSON 数组或文件路径，支持 `${AMAP_MAPS_API_KEY}` 插值；生产推荐 `stdio` 启动 `mcp-amap` |
| `DATA_DIR` | 本地 `./data`；镜像 `/app/data` | 统一数据目录，自动收口 `agent_checkpoints.db`、`personal_skills.db`、`user_memories.db`；显式设置 `DATABASE_URL` / `SKILLS_DYNAMIC_DB_PATH` / `MEMORY_DB_PATH` 时优先覆盖 |
| `SERVER_ALLOW_HEADER_IDENTITY` | `.env.example` 与镜像为 `false`（注：`config/settings.py` 代码默认 `true`） | 仅开发联调开启；**生产必须保持关闭**（`false`）。为 `false` 时服务端忽略 `X-User-Id` 等身份头，前端「偏好设置」里的「旅人记忆 ID」不生效，统一按 `local_guest` 处理 |
| `SERVER_CORS_ORIGINS` | 本地放行 `5173`/`4173`；镜像留空 | 逗号分隔的跨域白名单；生产同源部署时留空即可 |
| `AUTO_MIGRATE` | 单实例 `true`；Compose `false` | 单容器单 worker 启动时自动执行 `alembic upgrade head`；Compose 由 `migrate` 服务负责迁移 |

### 4.3 启动后端与前端 H5

**方式 A：前后端分离热更新联调（推荐本地开发）**

```bash
# 终端 1：执行迁移并启动 FastAPI（默认监听 127.0.0.1:8000）
uv run alembic upgrade head
uv run uvicorn server.app:app --host 127.0.0.1 --port 8000 --reload
```

> **本地 Vite 代理端口提示**：`web/vite.config.ts` 中的 `VITE_API_TARGET` 默认值为 `http://127.0.0.1:18000`，而 `uvicorn` 默认监听 `8000`。本地启动前端开发服务器时请显式指向 `8000`（或将后端启在 `18000`）：

```bash
# 终端 2（Bash / Zsh）：
VITE_API_TARGET=http://127.0.0.1:8000 npm --prefix web run dev

# 终端 2（PowerShell）：
$env:VITE_API_TARGET="http://127.0.0.1:8000"; npm --prefix web run dev
```

启动后访问 `http://127.0.0.1:5173`；健康探针位于 `http://127.0.0.1:8000/health`（注：当前代码返回 `"service": "lk-agent-runtime"`）。

**方式 B：构建 H5 产物并由 FastAPI 同源托管（模拟单容器线上行为）**

```bash
# 生产/同源构建留空 VITE_API_BASE_URL
npm --prefix web ci --include=dev && npm --prefix web run build
uv run alembic upgrade head
uv run uvicorn server.app:app --host 127.0.0.1 --port 8000
```

检测到 `web/dist/index.html` 后，访问 `http://127.0.0.1:8000` 即可直接打开「智游」H5 页面。

### 4.4 本地 CLI 交互调试

`cli.py` 直接消费图引擎事件流，默认低权限身份（`local_guest` / `guest`）与内存 `MemoryCheckpointStore`，无需先执行数据库迁移即可直接调试：

```bash
# 零 Key 本地演练（可用 --max-steps 测试熔断兜底，--raw-events 打印原始 SSE 帧）
uv run python cli.py --mock --max-steps 4

# 使用 .env 中的真实 LLM
uv run python cli.py
```

| 内置命令 | 用途 |
| :--- | :--- |
| `/as <role\|user roles>` | 切换身份测试双重 RBAC，如 `/as admin`、`/as guest`、`/as alice user,admin` |
| `/tools [schema]` | 查看工具 RBAC 权限矩阵；加 `schema` 检视隐藏 `ctx` 后的 OpenAI Schema |
| `/approve [意见]` | 批准当前挂起的高危工具人工审批并恢复执行 |
| `/reject [原因]` | 拒绝当前挂起的高危工具人工审批并恢复执行 |
| `/continue [补充]` | 从 `paused` 暂停态无损续跑（留空原地续写，传入文本则附带微调要求续跑） |
| `/state` | 查看 `RuntimeContext`、`AgentState`、`paused_state`、Checkpoint ID 与最近消息 |
| `/reload` | 热重载 `domain/prompts/*.yaml` 提示词（无需重启进程） |
| `/reset` | 清空对话历史并分配新 `session_id`（保留当前身份） |
| `/help` / `/exit` | 查看帮助 / 退出终端 |

---

## 5. 容器化与 Sealos + 阿里云 ACR 部署指南

### 5.1 Docker 三阶段镜像与安全运行时机制

`Dockerfile` 与 `entrypoint.sh` 针对单端口全栈部署做了以下固化：

1. **三阶段构建**：
   - `web`（`node:22-bookworm-slim`）：执行 `npm ci --include=dev && npm run build` 产出 `web/dist`（`ARG VITE_API_BASE_URL=""` 默认同源）。
   - `builder`（`python:3.12-slim-bookworm` + `uv:0.9.16`）：`ARG EXTRAS=mcp`，默认打包 `mcp` 可选依赖（注意 `Makefile` 中 `docker-build` 未传 `EXTRAS` 时默认为空字符串，手动构建可通过 `--build-arg EXTRAS=mcp,postgres` 调整）。
   - `runtime`（`python:3.12-slim-bookworm`）：复用 `node` / `npm` / `npx`，通过 npmmirror 全局预装 `@amap/amap-maps-mcp-server@0.0.8`（暴露 `mcp-amap` 命令，启动无需现场下载），安装 `gosu`，创建非 root 用户 `appuser`（UID/GID `10001:10001`），固定 `DATA_DIR=/app/data`、`APP_ENV=prod`、`SERVER_ALLOW_HEADER_IDENTITY=false`、`SERVER_CORS_ORIGINS=""` 与 `HEALTHCHECK /health`。
2. **`gosu` 挂卷权限修复与降权启动（`entrypoint.sh`）**：
   - 镜像以 `TRAVEL_DOCKER=1` 启动时，若当前为 root，先校验 `DATA_DIR` 绝对路径不在 `/|/app|/usr|/etc|/var|/home|/root|/tmp|$PWD` 等系统或应用根目录，再递归执行 `chown -hR 10001:10001 "$target"` 修复挂载卷属主，随后通过 `exec gosu 10001:10001 /app/entrypoint.sh "$@"` 降权执行迁移与服务。
   - 若部署平台禁止 root 或 `chown`，请预先授予 `10001:10001` 对持久卷的写权限并指定以该 UID/GID 运行。
   - 单实例默认 `AUTO_MIGRATE=true`（非 `memory` 后端时自动执行 `alembic upgrade head`），随后以 `uvicorn --workers 1` 启动。

单机构建与运行示例：

```bash
docker build -t travel-demo:latest .
docker run --env-file .env -p 8000:8000 -v travel_data:/app/data travel-demo:latest
```

### 5.2 Sealos 单实例（`1C 1G`）+ 阿里云 ACR 自动构建发布流程

> 以下均使用占位符，请替换为您的实际值，切勿将真实密钥、账号、密码或私有域名提交到仓库。

**核心资源与单实例约束**
- 推荐规格：单实例 `1C 1G`，**固定 1 副本、1 worker**（同会话并发锁与在途暂停管理器依赖进程内内存状态，切勿直接多副本扩容）。
- 网络与探针：容器端口 `8000`，存活/就绪探针 `GET /health`。
- 持久存储：挂载独立存储卷至 `/app/data`（对应 `DATA_DIR=/app/data`）。若从旧配置迁移，请移除显式的 `DATABASE_URL`、`MEMORY_DB_PATH`、`SKILLS_DYNAMIC_DB_PATH` 覆盖项并将已有 `.db` 文件迁入 `/app/data`。
- 安全边界：保持 `SERVER_ALLOW_HEADER_IDENTITY=false`；公网开放前应在网关层配置统一鉴权。关闭请求头身份后，默认访客共用 `local_guest` 身份（前端「偏好设置」中的 `X-User-Id` 不会生效），多用户场景请先接入可信用户身份再启用个性化记忆隔离。

**步骤 1：阿里云 ACR 云端自动构建规则**
- 在阿里云容器镜像服务（ACR）关联代码仓库并配置两条构建规则：
  - `branches:main -> latest`：本地 `git push origin main` 即可触发云端自动构建 `latest` 镜像（**无需本地执行 `docker push` 推镜像**）。
  - `release-v$version -> $version`：推送发布 Tag（例如 `git tag release-v0.2.0 && git push origin release-v0.2.0`）自动构建对应版本 `$version` 镜像，便于稳定发布与回滚。
- 镜像构建完成后，**Sealos 不会自动更新运行中容器**：
  - 使用 `latest` 时，在 Sealos 应用管理页点击**重启**以重新拉取最新镜像（确认拉取策略为 `imagePullPolicy: Always`）。
  - 使用发布版本时，在 Sealos「变更」页面将镜像 Tag 切换为目标 `$version`（例如 `0.2.0`）并更新应用。

**步骤 2：Sealos 私有镜像源配置（避坑）**
- 启用私有镜像源认证时，必须将域名与镜像路径拆分填写：
  - **镜像仓库地址**：只填 ACR 仓库域名（如 `<acr-registry-host>`）。
  - **镜像名**：只填 `<namespace>/<repo>:<tag>`（如 `<your-namespace>/travel-demo:latest` 或 `<your-namespace>/travel-demo:0.2.0`）。
  - **不要**在「镜像名」里重复带仓库域名，否则会拼接成双域名地址并触发 `ImagePullBackOff`。

**步骤 3：启动命令留空（避坑）**
- 镜像已通过 `entrypoint.sh` + `gosu`（`10001:10001`）自动完成 `/app/data` 权属修复、数据库迁移与服务启动。
- 在 Sealos 应用部署配置中，**「启动命令」与 `Arguments` 均保持留空**，避免覆盖默认 `ENTRYPOINT`。

**步骤 4：环境变量配置（含 `MCP_SERVERS_CONFIG` 格式避坑）**
- 在 Sealos 网页环境变量编辑器中按需填入以下变量（全占位符示例）：

```dotenv
APP_ENV=prod
DATA_DIR=/app/data
AUTO_MIGRATE=true
SERVER_ALLOW_HEADER_IDENTITY=false
SERVER_CORS_ORIGINS=
LLM_MOCK_MODE=false
LLM_API_KEY=<your-llm-api-key>
LLM_BASE_URL=<your-openai-compatible-base-url>
LLM_MODEL=<your-model-name>
ENABLED_EXTENSIONS=mcp,skills,memory
AMAP_MAPS_API_KEY=<your-amap-maps-api-key>
```

- 填写 `MCP_SERVERS_CONFIG` 时，**请去掉最外层单引号**，直接以 `[` 开头、`]` 结尾，保持单行 JSON，并通过预装命令 `mcp-amap` 以 `stdio` 模式启动高德官方 MCP：

```json
[{"name":"amap","transport":"stdio","command":"mcp-amap","env":{"AMAP_MAPS_API_KEY":"${AMAP_MAPS_API_KEY}"},"roles":["guest","user","admin"],"tool_prefix":"amap_"}]
```

### 5.3 Sealos DevBox 开发运行

- DevBox 需具备 Python 3.12、`uv`、Node.js 22 与 `npm`，项目根目录启动命令为 `sh entrypoint.sh`。
- 缺少 `web/dist` 产物时脚本会自动执行 `npm --prefix web ci --include=dev && npm --prefix web run build`；后续更新前端代码后需手动重新构建。
- 如在 DevBox 中启用 `mcp-amap`，需先执行一次全局预装：

```bash
npm install -g @amap/amap-maps-mcp-server@0.0.8 --registry=https://registry.npmmirror.com
```

### 5.4 Docker Compose 编排

`docker-compose.yml` 默认将 `AUTO_MIGRATE` 强制设为 `"false"`，由独立 `migrate` 服务先完成迁移再启动 `app`（当前 Compose 镜像名配置为 `lk-agent-runtime:${IMAGE_TAG:-latest}`，默认 `EXTRAS=mcp`）：

```bash
# 1. 默认轻量启动（SQLite + 单容器，先 migrate 再启 app）
docker compose up -d --build

# 2. 完整基础设施（应用 + PostgreSQL + Redis，--profile infra）
# 先在 .env 配置 DATABASE_URL=postgresql+asyncpg://<user>:<pass>@postgres:5432/<db>
# Bash / Zsh:
EXTRAS=mcp,postgres,memory docker compose --profile infra up -d --build
# PowerShell:
$env:EXTRAS="mcp,postgres,memory"; docker compose --profile infra up -d --build

# 3. 停止并清理全部服务
docker compose --profile infra down
```

---

## 6. 数据库迁移、扩展裁剪与测试检查

### 6.1 Alembic 数据库迁移

Alembic 通过 `alembic/env.py` 自动读取 `resolved_database_url`（兼容 SQLite 与 PostgreSQL，表结构见 [DATABASE.md](.agents/docs/DATABASE.md)）：

```bash
uv run alembic upgrade head                                        # 升级至最新版本
uv run alembic current                                             # 查看当前版本
uv run alembic check                                               # 校验 ORM 与迁移一致性
uv run alembic downgrade -1                                        # 回滚上一版本
uv run alembic revision --autogenerate -m "describe schema change" # 生成新迁移脚本
```

### 6.2 扩展按需裁剪与快捷命令（`Makefile`）

如需进一步裁剪当前保留的 3 个可选扩展（`mcp` / `skills` / `memory`），可使用 `Makefile` 快捷命令（自动删除目录、单测、清理 `.env` 的 `ENABLED_EXTENSIONS` 并验证 `core/` 零反向依赖）：

```bash
make help                                   # 查看全部快捷命令
make prune-mcp | prune-skills | prune-memory
make prune-ext EXT=memory                   # 裁剪指定扩展
make prune-all-extensions                   # 裁剪全部可选扩展，只保留极简内核
make verify-core-isolation                  # 验证 core/ 零反向依赖
```

> **Windows 提示**：若本地未安装 `make`，可在 Git Bash / WSL 中执行，或直接使用本文对应的 `uv` / `npm` / `docker` 命令。

### 6.3 质量检查与测试

```bash
uv run pytest -v                        # 后端单元测试（无需外部数据库）
uv run ruff check .                     # Python 静态代码检查
uv run alembic check                    # ORM 与迁移一致性校验
npm --prefix web run build              # 前端 TypeScript 类型检查 + Vite 构建
docker compose --profile infra config   # Compose 配置语法校验
```
