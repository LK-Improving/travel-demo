import type {
  AgentEventEnvelope,
  AgentEventType,
  CancelSessionResponse,
  ChatRequestPayload,
} from "../types/agent";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiRequestError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.code = code;
  }
}

export function createSessionId(): string {
  const raw =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID().replace(/-/g, "").slice(0, 12)
      : Math.random().toString(16).slice(2, 14).padEnd(12, "0");
  return `sess_${raw}`;
}

async function parseErrorResponse(response: Response): Promise<ApiRequestError> {
  let code = `HTTP_${response.status}`;
  let message = `请求失败（${response.status}）`;
  try {
    const json = (await response.json()) as Record<string, unknown>;
    const detail = json.detail;
    if (detail && typeof detail === "object") {
      const obj = detail as Record<string, unknown>;
      if (typeof obj.error === "string") code = obj.error;
      if (typeof obj.message === "string") message = obj.message;
    } else if (typeof json.error === "string") {
      code = json.error;
      if (typeof json.message === "string") message = json.message;
    } else if (typeof detail === "string") {
      message = detail;
    }
  } catch {
    // 保留默认状态码文案
  }
  return new ApiRequestError(message, response.status, code);
}

export interface StreamChatOptions {
  payload: ChatRequestPayload;
  userId?: string;
  signal?: AbortSignal;
  onHeaders?: (meta: { sessionId: string; traceId: string }) => void;
  onEvent: (event: AgentEventEnvelope) => void;
}

function parseSseBlock(block: string): AgentEventEnvelope | null {
  let eventType = "";
  const dataLines: string[] = [];

  for (const rawLine of block.split(/\r?\n/)) {
    const line = rawLine.trimEnd();
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      eventType = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return null;
  const rawJson = dataLines.join("\n");

  try {
    const parsed = JSON.parse(rawJson) as Partial<AgentEventEnvelope>;
    const resolvedType = (parsed.type || eventType) as AgentEventType;
    if (!resolvedType) return null;
    return {
      type: resolvedType,
      data: (parsed.data && typeof parsed.data === "object" ? parsed.data : {}) as Record<
        string,
        unknown
      >,
      trace_id: typeof parsed.trace_id === "string" ? parsed.trace_id : "",
      session_id: typeof parsed.session_id === "string" ? parsed.session_id : "",
      node: typeof parsed.node === "string" ? parsed.node : null,
      timestamp: typeof parsed.timestamp === "number" ? parsed.timestamp : Date.now() / 1000,
    };
  } catch {
    return null;
  }
}

/**
 * 原生 fetch + ReadableStream 消费 POST /api/v1/chat SSE 事件流。
 */
export async function streamChat({
  payload,
  userId,
  signal,
  onHeaders,
  onEvent,
}: StreamChatOptions): Promise<void> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    Accept: "text/event-stream",
  };
  if (payload.session_id) {
    headers["X-Session-Id"] = payload.session_id;
  }
  if (userId && userId.trim()) {
    headers["X-User-Id"] = userId.trim();
  }

  const response = await fetch(`${API_BASE}/api/v1/chat`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const headerSessionId = response.headers.get("X-Session-Id") || payload.session_id || "";
  const headerTraceId = response.headers.get("X-Trace-Id") || "";
  onHeaders?.({ sessionId: headerSessionId, traceId: headerTraceId });

  if (!response.body) {
    throw new ApiRequestError("服务端未返回可读 SSE 响应流。", 500, "EMPTY_STREAM_BODY");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? "";

      for (const block of parts) {
        if (!block.trim()) continue;
        const parsed = parseSseBlock(block);
        if (parsed) {
          onEvent(parsed);
        }
      }
    }

    buffer += decoder.decode();
    if (buffer.trim()) {
      const parsed = parseSseBlock(buffer);
      if (parsed) {
        onEvent(parsed);
      }
    }
  } finally {
    reader.releaseLock();
  }
}

/**
 * 显式暂停接口：立即触发后端取消信号、落盘 paused Checkpoint 并释放 SessionLock。
 */
export async function cancelSessionRun(
  sessionId: string,
  reason = "user_clicked_pause",
): Promise<CancelSessionResponse> {
  const response = await fetch(
    `${API_BASE}/api/v1/sessions/${encodeURIComponent(sessionId)}/cancel`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ reason }),
    },
  );

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  return (await response.json()) as CancelSessionResponse;
}
