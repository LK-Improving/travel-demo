export type AgentEventType =
  | "run_start"
  | "node_start"
  | "node_end"
  | "thinking"
  | "text_delta"
  | "text_done"
  | "tool_call"
  | "tool_result"
  | "permission_denied"
  | "approval_required"
  | "approval_resolved"
  | "run_paused"
  | "max_steps_fallback"
  | "error"
  | "run_end";

export interface AgentEventEnvelope {
  type: AgentEventType;
  data: Record<string, unknown>;
  trace_id: string;
  session_id: string;
  node: string | null;
  timestamp: number;
}

export interface ChatRequestPayload {
  message?: string | null;
  session_id?: string | null;
  resume_paused?: boolean;
  max_steps?: number;
}

export interface CancelSessionResponse {
  session_id: string;
  cancelled: boolean;
  status: string;
  checkpoint_id?: string | null;
  message: string;
}

export type AppPhase = "welcome" | "generating" | "paused" | "completed";

export interface TraceStep {
  id: string;
  kind: "thinking" | "tool" | "status";
  title: string;
  status: "running" | "done" | "error";
  toolName?: string;
  toolCallId?: string;
  arguments?: Record<string, unknown>;
  resultPreview?: string;
  durationMs?: number;
  isAmap?: boolean;
}

export interface ConversationTurn {
  id: string;
  userMessage: string;
  isSupplementResume?: boolean;
  traceSteps: TraceStep[];
  traceExpanded: boolean;
  amapCallCount: number;
  rawContent: string;
  status: "generating" | "paused" | "completed" | "error";
  errorMessage?: string;
  poiImages: Record<string, string>;
  budgetTarget?: number;
}

export interface UserPreferences {
  defaultDestination: string;
  defaultBudget: string;
  defaultPreferences: string[];
  paceNote: string;
  userId: string;
}
