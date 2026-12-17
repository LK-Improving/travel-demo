# HTTP 与 SSE 接口契约 (`.agents/docs/API.md`)

> 本文档为 `travel-demo`（「智游」，基于 `lk-agent-runtime`）HTTP/SSE 接口字段、请求头、事件流与错误码的唯一文档来源，与 `server/` 实现及运行时 `/openapi.json` 保持同步。

## 1. 通用约定

- **基础路由前缀**：`/api/v1`（系统探针 `/health` 位于根路径）。
- **同源 H5 静态托管**（`server/app.py`）：检测到 `web/dist/index.html` 时，`/assets` 挂载静态构建资源，其余未匹配的 `GET`/`HEAD` 页面路由返回 `web/dist/index.html`（响应头 `Cache-Control: no-cache`）；`/api`、`/assets` 及其子路径保留原始错误响应。
- **SSE 响应头**：`POST /api/v1/chat` 与流式 `POST /api/v1/resume` 均返回 `Cache-Control: no-cache`、`Connection: keep-alive` 与 `X-Accel-Buffering: no`。
- **CORS 策略**（`server/app.py`）：由 `SERVER_CORS_ORIGINS` 控制，非空时在最外层挂载纯 ASGI `CORSMiddleware`（不缓冲 SSE，且确保 `409` 冲突响应携带 CORS 头），`expose_headers` 包含 `X-Session-Id`、`X-Trace-Id`、`X-Session-Lock`、`X-Approval-Id`；生产同源部署默认留空不挂载。
- **默认身份与请求头**（`server/dependencies.py`）：
  - 未传身份头时默认低权限：`user_id=local_guest`、`roles=["guest"]`、`tenant_id="default"`。
  - 当 `SERVER_ALLOW_HEADER_IDENTITY=true`（仅限本地开发联调）时可识别：`X-User-Id`、`X-User-Roles`（逗号分隔）、`X-Tenant-Id`、`X-Session-Id`。
  - 默认值与行为说明：`config/settings.py` 代码默认值为 `true`，而 `.env.example`、`Dockerfile`、`entrypoint.sh` 均显式默认 `false`。生产环境必须保持 `false` 并由上游网关接入统一鉴权；当该开关为 `false` 时，服务端会忽略 `X-User-Id` 等请求头（前端「偏好设置」中配置的「旅人记忆 ID」不会生效，统一归属默认访客身份）。
- **同会话并发锁中间件**（`server/middleware.py`）：
  - 保护路径前缀：`/api/v1/chat`、`/api/v1/resume`（写方法 `POST`/`PUT`/`PATCH`/`DELETE`）。
  - 注意：`POST /api/v1/sessions/{session_id}/cancel` **不受**写锁拦截，确保移动端在 SSE 流推送期间点击暂停能立即触达后端取消管理器，并在流收尾后由中间件 `finally` 立即释放会话锁。
  - `session_id` 提取优先级：`X-Session-Id` 请求头 → `?session_id=` 查询参数 → JSON Body `session_id`。
  - 响应头：`X-Session-Lock: acquired`（成功持锁）或 `X-Session-Lock: conflict`（并发冲突）。

---

## 2. 系统健康检查

### `GET /health`
- **200 响应字段**：
  - `status`（`"ok"`）
  - `service`（当前运行时 `server/app.py` 返回 `"lk-agent-runtime"`）
  - `app_env`、`llm_mock_mode`、`checkpoint_backend`
  - `tracing_enabled`、`tracing_backend`、`tracing_degraded`
  - `enabled_extensions`（字符串数组）、`loaded_extensions`（`ExtensionLoadResult` 对象数组）
  - `active_locked_sessions`（当前持锁 `session_id` 数组）

---

## 3. 对话、主动暂停与会话管理（`server/chat.py`）

### `POST /api/v1/chat`（SSE 流式，支持暂停后无缝续跑）
- **请求体（`ChatRequest`）**：
  - `message: str | None`（当 `resume_paused=false` 时必填且非空；当 `resume_paused=true` 直接续跑时可省略或为空字符串；也可在 `resume_paused=true` 时传入补充要求追加进 `AgentState` 微调续跑）
  - `session_id: str | None`（可选，同会话自动加载最新 Checkpoint；`resume_paused=true` 时需指向处于 `paused` 状态的会话）
  - `resume_paused: bool = false`（是否从 `paused` 暂停断点无损续跑：直接继续或带补充要求继续，均不重复调用已完成工具）
  - `attachments: list[dict] | None`（可选，仅接受 `AttachmentRef` 引用，必须包含 `attachment_id` 与 `attachment://` 前缀 `storage_uri`，严禁内联 Base64）
  - `max_steps: int | None`（可选，`1..50`）
- **成功响应**：`200 OK`，`Content-Type: text/event-stream`，响应头含 `Cache-Control: no-cache`、`Connection: keep-alive`、`X-Accel-Buffering: no`、`X-Session-Id`、`X-Trace-Id`、`X-Session-Lock: acquired`。
- **SSE 帧格式**（`core/events.py` `AgentEvent.to_sse()`）：
  ```text
  event: <EventType>
  data: {"type":"...","data":{...},"trace_id":"...","session_id":"...","node":null,"timestamp":0.0}
  ```
- **SSE `EventType` 枚举**：`run_start`、`node_start`、`node_end`、`thinking`、`text_delta`、`text_done`、`tool_call`、`tool_result`、`permission_denied`、`approval_required`、`approval_resolved`、`run_paused`、`max_steps_fallback`、`error`、`run_end`。
- **暂停收尾事件约定**：收到 `/cancel` 信号后，内核安全保存已完成工具结果与半截文本并落盘 `status="paused"` 的 Checkpoint，随后按序发送 `run_paused`（含 `checkpoint_id`、`reason`、`resume_node`、`partial_text`、`remaining_tool_calls_count`、`step`）与 `run_end`（`status="paused"`），最后立即释放 `SessionLockManager` 锁。

### `POST /api/v1/chat/sync`（同步 JSON）
- **请求体**：同 `ChatRequest`（同样支持 `resume_paused` 续跑）。
- **200 响应（`ChatSyncResponse`）**：`session_id`、`trace_id`、`status`、`answer`、`total_steps`、`checkpoint_id`、`pending_approval`。

### `POST /api/v1/sessions/{session_id}/cancel`（显式暂停在途生成）
- **用途**：供移动端/前端点击“暂停”按钮时立即触发后端取消信号，避免弱网或代理下的断流感知延迟。
- **请求体（可选 `CancelSessionRequest`）**：`{"reason": "..."}`（支持空 Body）。
- **200 响应（`CancelSessionResponse`）**：
  - 在途任务存在时：`{"session_id": "...", "cancelled": true, "status": "cancelling", "checkpoint_id": null, "message": "..."}`。
  - 无在途任务但会话存在时（幂等）：`{"session_id": "...", "cancelled": false, "status": "<latest_status>", "checkpoint_id": "...", "message": "..."}`。
- **404 响应**：会话不存在且无在途任务时返回 `SESSION_NOT_FOUND`。

### `GET /api/v1/sessions/{session_id}`
- **200 响应**：`session_id`、`checkpoint_id`、`parent_checkpoint_id`、`graph_name`、`user_id`、`status`、`created_at`、`state_summary`（含 `is_paused`、`paused_node`、`paused_partial_text`、`paused_remaining_tool_calls`）、`pending_approval`。

### `DELETE /api/v1/sessions/{session_id}`
- **200 响应**：`{"session_id": "...", "deleted_checkpoints": <int>}`。

---

## 4. 人工审批恢复（`server/resume.py`）

### `GET /api/v1/approvals/{session_id}`
- **200 响应**：`ApprovalRecord`（`approval_id`、`session_id`、`checkpoint_id`、`tool_call_id`、`tool_name`、`arguments`、`requested_by`、`required_roles`、`status`、`reviewer_id`、`review_comment`、`created_at`、`resolved_at`）。

### `POST /api/v1/resume`
- **请求体（`ResumeRequest`）**：
  - `session_id: str`（必填）
  - `approved: bool`（必填，`true` 批准执行 / `false` 拒绝执行）
  - `approval_id: str | None`（可选，传入时必须与当前挂起审批单一致）
  - `comment: str | None`（可选）
  - `edited_arguments: dict | None`（可选，批准时覆盖挂起工具入参）
  - `stream: bool = true`（`true` 返回 SSE 事件流，响应头含 `Cache-Control: no-cache`、`Connection: keep-alive`、`X-Accel-Buffering: no`、`X-Session-Id`、`X-Approval-Id`；`false` 返回 `ResumeSyncResponse` JSON）
  - `max_steps: int | None`（可选，`1..50`）
- **鉴权规则**：打开流之前校验审批人 `RuntimeContext` 必须满足挂起工具所需 `roles`，不满足返回 `403`。

---

## 5. 统一错误码表

> FastAPI `HTTPException` 返回 `{"detail": {"error": "...", "message": "..."}}`；中间件拦截返回顶层 `{"error": "...", "message": "...", "session_id": "..."}`。

| HTTP 状态码 | 错误码 (`error`) | 触发场景 |
| :--- | :--- | :--- |
| `400` | `INLINE_BASE64_FORBIDDEN` | 对话 `attachments` 中夹带 Base64 / `data:URI` |
| `400` | `INVALID_ATTACHMENT_REF` | `attachments` 缺少 `attachment_id` 或非法 `storage_uri` |
| `400` | `APPROVAL_ID_MISMATCH` | `/resume` 传入的 `approval_id` 与当前挂起审批单不匹配 |
| `403` | `APPROVAL_PERMISSION_DENIED` | 审批人角色不满足挂起工具所需 `roles` |
| `404` | `SESSION_NOT_FOUND` | 查询、取消或续跑不存在的会话 Checkpoint |
| `404` | `NO_PENDING_APPROVAL` | 会话无待人工审批任务 |
| `409` | `SESSION_CONCURRENT_CONFLICT` | 同 `session_id` 已有在途写/流式请求 |
| `409` | `PENDING_APPROVAL_EXISTS` | 会话处于挂起审批状态时直接发起新对话 |
| `409` | `SESSION_NOT_PAUSED` | 对非 `paused` 状态会话传 `resume_paused=true` |
| `422` | `VALIDATION_ERROR` | 请求体校验失败（如 `resume_paused=false` 时 `message` 为空） |
