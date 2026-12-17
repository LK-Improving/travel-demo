# 数据存储与迁移规范 (`.agents/docs/DATABASE.md`)

> 本文档为 `travel-demo`（「智游」）关系型表结构、`DATA_DIR` 统一持久目录、Alembic 迁移边界及扩展独立存储的唯一文档来源。

## 1. 统一持久目录与连接解析

- **统一数据目录（`DATA_DIR`）**：本地默认 `./data`（`config/settings.py` `data_dir`），Docker 镜像内固定为 `/app/data`。单容器/Sealos 部署将持久卷挂载至 `/app/data`，由 `entrypoint.sh` 校验目录安全性并通过 `gosu 10001:10001` 维护属主权限。
- **覆盖优先级**：未显式设置独立路径变量时，核心库与各扩展 SQLite 均默认落盘于 `${DATA_DIR}/`；若旧配置中显式设置了 `DATABASE_URL`、`SKILLS_DYNAMIC_DB_PATH` 或 `MEMORY_DB_PATH`，则显式覆盖项优先。迁移至统一目录时请移除旧覆盖项并将已有 `.db` 文件迁入 `${DATA_DIR}`。
- **迁移执行分流**：
  - 单实例单 worker（`entrypoint.sh`）：默认 `AUTO_MIGRATE=true`，当 `CHECKPOINT_BACKEND != memory` 时启动自动执行 `alembic upgrade head` 初始化空卷。
  - Docker Compose / 独立迁移流程：`docker-compose.yml` 强制 `AUTO_MIGRATE="false"`，由独立 `migrate` 服务先行完成迁移后再启动 `app`。

---

## 2. 核心关系型存储（SQLAlchemy 2.0 + Alembic）

- **ORM 定义**：`core/checkpoint.py`（`Base`、`CheckpointORM`、`ApprovalORM`）。
- **连接配置**：`config/settings.py` 的 `DATABASE_URL` → `resolved_database_url`：
  - 默认 SQLite：`DATABASE_URL` 留空时自动解析为 `sqlite+aiosqlite:///${DATA_DIR}/agent_checkpoints.db`（连接时自动开启 `PRAGMA foreign_keys=ON`）。
  - 生产可选 PostgreSQL：`postgresql+asyncpg://...`（需安装 `--extra postgres`）；标准 `postgresql://` / `postgres://` 与 `sqlite:///` 前缀会被自动规范化为异步驱动。
- **迁移目录**：`alembic.ini`、`alembic/env.py`、`alembic/versions/0001_init_checkpoints.py`（当前 `head`：`0001_init_checkpoints`）。

### 2.1 `agent_checkpoints`

| 列名 | 类型 | 约束 / 索引 | 说明 |
| :--- | :--- | :--- | :--- |
| `checkpoint_id` | `String(64)` | PK | 快照唯一 ID（`ckpt_<hex>`） |
| `parent_checkpoint_id` | `String(64)` | Nullable, Index | 上一条快照 ID，形成状态链 |
| `session_id` | `String(128)` | Not Null, Index | 会话 ID |
| `graph_name` | `String(128)` | Not Null | 图名称（当前为 `zhiyou_travel_planner`） |
| `user_id` | `String(128)` | Not Null, Index | 触发用户 ID |
| `tenant_id` | `String(128)` | Not Null, Default `'default'` | 租户 ID |
| `status` | `String(32)` | Not Null, Index | `running` / `paused` / `awaiting_approval` / `completed` / `max_steps_fallback` / `error` |
| `step_count` | `Integer` | Not Null, Default `0` | 本轮执行步数 |
| `state_json` | `Text` | Not Null | `AgentState` 序列化 JSON（严禁含图片 Base64） |
| `metadata_json` | `Text` | Not Null, Default `'{}'` | 附加元数据 JSON |
| `created_at` | `DateTime(timezone=True)` | Not Null, Index | UTC 创建时间 |

### 2.2 `agent_approvals`

| 列名 | 类型 | 约束 / 索引 | 说明 |
| :--- | :--- | :--- | :--- |
| `approval_id` | `String(64)` | PK | 审批单号（`appr_<hex>`） |
| `session_id` | `String(128)` | Not Null, Index | 会话 ID |
| `checkpoint_id` | `String(64)` | FK → `agent_checkpoints.checkpoint_id` (`ON DELETE CASCADE`), Index | 关联中断快照 |
| `tool_call_id` | `String(128)` | Not Null | 对应 LLM `tool_call_id` |
| `tool_name` | `String(128)` | Not Null | 挂起工具名 |
| `arguments_json` | `Text` | Not Null, Default `'{}'` | 原始入参 JSON |
| `requested_by` | `String(128)` | Not Null | 发起用户 ID |
| `required_roles_json` | `Text` | Not Null, Default `'[]'` | 允许审批的角色列表 JSON |
| `status` | `String(32)` | Not Null, Default `'pending'`, Index | `pending` / `approved` / `rejected` / `expired` |
| `reviewer_id` | `String(128)` | Nullable | 审批人 ID |
| `review_comment` | `Text` | Nullable | 审批意见/拒绝原因 |
| `created_at` | `DateTime(timezone=True)` | Not Null, Index | UTC 创建时间 |
| `resolved_at` | `DateTime(timezone=True)` | Nullable | UTC 处理时间 |

---

## 3. 扩展层独立存储（不纳入核心 Alembic，确保可一键裁剪）

| 扩展 | 默认路径 / 后端（显式环境变量优先覆盖） | 表 / 索引结构 | 隔离键 |
| :--- | :--- | :--- | :--- |
| `extensions/skills` | `${DATA_DIR}/personal_skills.db`（`SKILLS_DYNAMIC_DB_PATH` 覆盖）或内存 | `personal_skills`（PK: `tenant_id, user_id, name`） | `tenant_id` + `user_id` |
| `extensions/memory` | `${DATA_DIR}/user_memories.db`（`MEMORY_DB_PATH` 覆盖）或内存 | `user_memories`（索引：`scope_active`, `scope_hash`；含 `is_active`, `superseded_by`） | `tenant_id` + `user_id` |

> **边界原则**：扩展层的独立 SQLite 存储由各扩展自行管理，严禁写入核心 Alembic 迁移。
