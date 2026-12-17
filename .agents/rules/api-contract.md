# 接口契约规则

在新增、修改或调用 HTTP/SSE 接口（`server/**` 或 `core/events.py`）时读取本规则。

## 项目约定

- 接口契约唯一文档来源：`.agents/docs/API.md` 与 FastAPI 运行时生成的 `/openapi.json`。
- 依赖注入规范：路由参数统一使用 `Annotated[..., Depends(...)]`（定义于 `server/dependencies.py` 的 `ContainerDep`、`RuntimeContextDep`）。
- 鉴权边界：`get_runtime_context` 默认构造低权限身份（`local_guest` / `guest`）；注意 `config/settings.py` 代码默认 `server_allow_header_identity=True`，而 `.env.example`、`Dockerfile`、`entrypoint.sh` 显式默认 `false`。生产部署必须保持 `false` 并由上游网关接入统一鉴权（关闭时服务端忽略前端传来的 `X-User-Id` 等身份头）。
- 可选扩展路由与同源静态托管：如未来新增可选扩展子路由，必须在 `server/app.py` 中使用 `contextlib.suppress(ImportError)` 条件挂载；`web/dist` 同源托管仅对非 `/api`、非 `/assets` 的 `GET`/`HEAD` 404 做 SPA 回退，保留接口与资源原始错误响应。

## 约束

- 字段名、SSE 事件类型与错误码以 `.agents/docs/API.md` 为准，不猜测；任何接口或事件变更必须同步更新 `.agents/docs/API.md` 与调用方测试。
- **纯 ASGI 中间件与并发锁**：
  - 禁止将 `SessionConcurrencyLockMiddleware` 改为 Starlette `BaseHTTPMiddleware`（避免缓冲 SSE 流或提前释放锁）；条件挂载的 `CORSMiddleware` 保持位于最外层并暴露 `X-Session-Id`、`X-Trace-Id`、`X-Session-Lock`、`X-Approval-Id`。
  - 同 `session_id` 并发写/流式请求必须在流结束或客户端断开前持续持锁并拒绝冲突请求；不同 `session_id` 必须保持并行无阻塞；`POST /api/v1/sessions/{session_id}/cancel` 保持不受写锁拦截。
- **人工审批恢复安全**：`/api/v1/resume` 必须在打开 `StreamingResponse` 前完成挂起审批核验与审批人 RBAC 权限校验，确保越权审批直接返回结构化 HTTP 错误而非 200 流中断。
- **防 Base64 进 State**：对话接口接收 `attachments` 时必须拒绝内联 Base64 / `data:URI`，仅允许轻量 `AttachmentRef` 引用进入 `AgentState`。

## 验证清单

- 覆盖成功、参数校验失败、RBAC 越权、同会话并发冲突、显式暂停与续跑、挂起审批拦截、空态/不存在资源，以及 SSE 正常完成（`run_end`）、错误（`error`）与取消断连时的锁释放。
- 验证命令见 `AGENTS.md`「常用命令」。
