# 可插拔扩展插件规范

在修改 `extensions/**` 时读取本规则。

## 隔离与动态加载约定

- `extensions/__init__.py` 严禁静态导入具体插件子目录（当前保留 `mcp`、`skills`、`memory`），确保删除任意目录绝不导致 `core/`、`cli.py` 或 `server/app.py` 报 `ImportError`。
- 所有重型可选依赖（如 `mcp`、`redis`、`asyncpg`、`opentelemetry-*`）必须隔离在 `pyproject.toml` 的 `[project.optional-dependencies]`，并在插件内通过 `importlib.import_module` 延迟导入；缺依赖时抛出明确的 `ModuleNotFoundError` 子类或按开关优雅降级，不阻断主服务启动。
- 插件专属环境变量在各自插件的 `Config.from_env()` 中独立解析，不向 `config/settings.py` 扩散；SQLite 路径默认跟随 `DATA_DIR`（支持插件自身路径环境变量覆盖）。
- 每个插件提供标准入口：`EXTENSION_NAME`、`EXTENSION_VERSION`、`setup(ext_ctx)`，以及按需提供 `async def startup(ext_ctx)` 与 `async def shutdown(ext_ctx)`；卸载时必须回收连接、移除已注册的 `before_run`/`after_run` 钩子并注销工具。

## 各插件关键安全与边界约束

- `extensions/mcp`（外部 MCP 工具桥接）：外部 MCP 工具默认最小权限 `roles=["admin"]`（本仓高德只读 `mcp-amap` `stdio` 服务由 `MCP_SERVERS_CONFIG` 显式配置放行 `guest/user/admin`）；通过 `register_dynamic_tool` 自动剔除外部 Schema 中的 `ctx`，转发调用远端或子进程 MCP 时绝不泄露内部 `RuntimeContext`。
- `extensions/skills`（渐进式披露技能目录）：`before_run` Hook 仅注入名称与一句话简介，完整 `SKILL.md` 仅由 `load_skill` 按需读取；`skill_name` 必须经白名单正则与 `Path.resolve().is_relative_to()` 双重防路径穿越校验；个人动态技能按 `tenant_id + user_id` 严格隔离，默认持久化至 `${DATA_DIR}/personal_skills.db`。
- `extensions/memory`（ToC 长期个性化记忆）：所有读写必须强校验非空 `tenant_id + user_id`；`before_run` 召回同时限制 Top-K 条数与总字数上限；`after_run` 必须通过后台异步 Task 非阻塞抽取，支持内容去重与同 `memory_key` 冲突覆盖，并在 `shutdown()` 时刷盘；`recall_user_memory` 自动隐藏 `ctx` 且不暴露 `user_id`/`tenant_id` 入参，默认持久化至 `${DATA_DIR}/user_memories.db`。

## 验证清单

- 不安装任何可选重依赖的情况下，对应插件单测必须全绿（对可选 SDK 使用 Mock 验证降级与权限逻辑）。
- 同步核对 `Makefile` 对应 `prune-<ext>` 裁剪命令是否能完整清理插件目录、单测及关联配置。
- 验证命令见 `AGENTS.md`「常用命令」。
