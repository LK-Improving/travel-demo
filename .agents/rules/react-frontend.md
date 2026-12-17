# React 前端规则（智游 H5）

在修改 `web/**`（`.ts`、`.tsx`、组件、工具函数、样式或前端构建配置）时读取本规则。

## 项目约定

- 技术栈：React 19、TypeScript 5.7、Vite 6、Tailwind CSS 3、`lucide-react`、`react-markdown`（`^10.1.0`）、`remark-gfm`（`^4.0.1`）。
- 目录分工：
  - 状态编排与会话生命周期：`web/src/App.tsx`
  - 展示与交互组件：`web/src/components/`（`Header`、`WelcomeView`、`ThinkingTrace`、`ItineraryRenderer`、`FloatingControls`、`PreferencesSheet`）
  - 协议与请求层：`web/src/api/chatStream.ts`（原生 `fetch` + `ReadableStream` SSE 解析与 `/cancel` 调用）、`web/src/types/agent.ts`
  - 领域解析与文案映射：`web/src/utils/itineraryParser.ts`、`web/src/utils/traceMapper.ts`

## 分层与关键约束

- **`ItineraryRenderer.tsx` 双模式渲染**：
  - 常规行程优先经 `parseItineraryContent` 渲染为杂志风每日时间轴与分项预算卡片；遇到 Markdown 表格或卡片无法表达的小标题时，整段降级为 `react-markdown` + `remark-gfm` 渲染以保持混排顺序。
  - GFM 表格必须包裹局部横向滚动容器（`overflow-x-auto`），避免撑破移动端 `max-w-[430px]` 视口。
  - 必须保留 `skipHtml` 防止原始 HTML 注入；Markdown `img` 屏蔽渲染以防外链裂图，点位缩略图仅由 `StopThumbnail` 按 `onError` 优雅隐藏。
  - 解析前保留句末标点（`。！？；…`）与 `##` / `###` 标题粘连的换行预处理，确保流式输出或续写拼接时标题正常分节。
- **中性思考与进度文案（`traceMapper.ts` 等）**：
  - 思考轨迹、工具调用提示与底部状态胶囊文案必须仅基于真实入参和工具返回结果生成，**禁止在未获得工具结果前假设特定城市设施或天气**（例如不得默认假设目的地有地铁、不得默认假设为雨天或室内避雨）。
- **SSE 暂停/续跑与身份头边界**：
  - HTTP/SSE 协议细节留在 `web/src/api/chatStream.ts`；点击暂停必须优先请求 `POST /api/v1/sessions/{session_id}/cancel` 并配合超时 `AbortController` 保底中断，避免弱网下会话锁长时间占用。
  - `PreferencesSheet.tsx` 中的「旅人记忆 ID」通过 `X-User-Id` 请求头发送，仅在后端 `SERVER_ALLOW_HEADER_IDENTITY=true`（开发联调）时生效；生产默认 `false` 时后端会忽略该请求头。
- **本地联调端口差异与生产同源构建**：
  - `web/vite.config.ts` 中 `VITE_API_TARGET` 默认指向 `http://127.0.0.1:18000`，而后端 `uvicorn` 默认监听 `127.0.0.1:8000`；本地开发联调时需显式设置 `VITE_API_TARGET=http://127.0.0.1:8000`（或将后端启动在 `18000`）。
  - 生产同源部署构建留空 `VITE_API_BASE_URL`，由 FastAPI 托管 `web/dist`。

## 交付与验证

- 界面改动需覆盖欢迎态（`welcome`）、流式生成态（`generating`）、暂停与直接/补充续跑态（`paused`）、完成态（`completed`）及异常兜底提示。
- 验证命令见 `AGENTS.md`「常用命令」（至少执行 `npm --prefix web run build` 确保 `tsc -b && vite build` 通过）。
