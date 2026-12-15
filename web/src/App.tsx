import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiRequestError,
  cancelSessionRun,
  createSessionId,
  streamChat,
} from "./api/chatStream";
import { FloatingControls } from "./components/FloatingControls";
import { Header } from "./components/Header";
import { ItineraryRenderer } from "./components/ItineraryRenderer";
import { PreferencesSheet } from "./components/PreferencesSheet";
import { ThinkingTrace } from "./components/ThinkingTrace";
import { WelcomeView } from "./components/WelcomeView";
import type {
  AgentEventEnvelope,
  AppPhase,
  ConversationTurn,
  TraceStep,
  UserPreferences,
} from "./types/agent";
import {
  cleanThinkingText,
  describeNodeStatus,
  describeToolCallStart,
  describeToolResult,
  extractBudgetFromText,
  extractCityFromText,
  inferStreamingPillStatus,
  isAmapToolName,
} from "./utils/traceMapper";

const PREFS_STORAGE_KEY = "zhiyou_travel_preferences_v1";

const DEFAULT_PREFERENCES: UserPreferences = {
  defaultDestination: "杭州 · 3天2晚",
  defaultBudget: "¥2000左右",
  defaultPreferences: ["艺术看展", "地道小吃"],
  paceNote: "节奏舒缓些",
  userId: "local_guest",
};

function loadSavedPreferences(): UserPreferences {
  try {
    const raw = localStorage.getItem(PREFS_STORAGE_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const parsed = JSON.parse(raw) as Partial<UserPreferences>;
    return {
      defaultDestination:
        typeof parsed.defaultDestination === "string" && parsed.defaultDestination.trim()
          ? parsed.defaultDestination
          : DEFAULT_PREFERENCES.defaultDestination,
      defaultBudget:
        typeof parsed.defaultBudget === "string" && parsed.defaultBudget.trim()
          ? parsed.defaultBudget
          : DEFAULT_PREFERENCES.defaultBudget,
      defaultPreferences: Array.isArray(parsed.defaultPreferences)
        ? parsed.defaultPreferences.filter((x): x is string => typeof x === "string")
        : DEFAULT_PREFERENCES.defaultPreferences,
      paceNote:
        typeof parsed.paceNote === "string" ? parsed.paceNote : DEFAULT_PREFERENCES.paceNote,
      userId:
        typeof parsed.userId === "string" && parsed.userId.trim()
          ? parsed.userId
          : DEFAULT_PREFERENCES.userId,
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

function makeId(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}

export default function App() {
  const [phase, setPhase] = useState<AppPhase>("welcome");
  const [sessionId, setSessionId] = useState<string>(() => createSessionId());
  const [destinationLabel, setDestinationLabel] = useState<string>("");
  const [turns, setTurns] = useState<ConversationTurn[]>([]);
  const [pillStatus, setPillStatus] = useState<string>("正在规划您的行程...");
  const [isCancelling, setIsCancelling] = useState<boolean>(false);
  const [prefsOpen, setPrefsOpen] = useState<boolean>(false);
  const [preferences, setPreferences] = useState<UserPreferences>(loadSavedPreferences);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const cancelTimerRef = useRef<number | null>(null);
  const cancelRequestedRef = useRef<boolean>(false);
  const sessionIdRef = useRef<string>(sessionId);
  const bottomAnchorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    sessionIdRef.current = sessionId;
  }, [sessionId]);

  const clearCancelTimer = useCallback(() => {
    if (cancelTimerRef.current !== null) {
      window.clearTimeout(cancelTimerRef.current);
      cancelTimerRef.current = null;
    }
  }, []);

  const handleSavePreferences = (next: UserPreferences) => {
    setPreferences(next);
    try {
      localStorage.setItem(PREFS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // 隐私模式静默跳过持久化
    }
  };

  const updateTurnById = useCallback(
    (turnId: string, updater: (prev: ConversationTurn) => ConversationTurn) => {
      setTurns((prev) => prev.map((t) => (t.id === turnId ? updater(t) : t)));
    },
    [],
  );

  const handleToggleTrace = (turnId: string) => {
    updateTurnById(turnId, (t) => ({ ...t, traceExpanded: !t.traceExpanded }));
  };

  const runStreamForTurn = useCallback(
    async (options: {
      turnId: string;
      targetSessionId: string;
      message?: string | null;
      resumePaused?: boolean;
    }) => {
      const { turnId, targetSessionId, message, resumePaused = false } = options;

      clearCancelTimer();
      cancelRequestedRef.current = false;
      setIsCancelling(false);
      setBannerError(null);
      setPhase("generating");
      setPillStatus(resumePaused ? "正在从断点无缝续跑..." : "正在解析您的旅行需求...");

      const controller = new AbortController();
      abortRef.current = controller;

      let streamFinalized = false;

      const markPaused = () => {
        if (streamFinalized) return;
        streamFinalized = true;
        clearCancelTimer();
        setIsCancelling(false);
        setPhase("paused");
        updateTurnById(turnId, (t) => ({
          ...t,
          status: "paused",
          traceExpanded: false, // 暂停态自动折叠为紧凑单行摘要
          traceSteps: t.traceSteps.map((s) =>
            s.status === "running" ? { ...s, status: "done" } : s,
          ),
        }));
      };

      const markCompleted = () => {
        if (streamFinalized) return;
        streamFinalized = true;
        clearCancelTimer();
        setIsCancelling(false);
        setPhase("completed");
        updateTurnById(turnId, (t) => ({
          ...t,
          status: "completed",
          traceExpanded: false,
          traceSteps: t.traceSteps.map((s) =>
            s.status === "running" ? { ...s, status: "done" } : s,
          ),
        }));
      };

      const handleEvent = (ev: AgentEventEnvelope) => {
        if (ev.session_id) {
          setSessionId(ev.session_id);
          sessionIdRef.current = ev.session_id;
        }

        switch (ev.type) {
          case "node_start": {
            const nodeName = typeof ev.data.node === "string" ? ev.data.node : ev.node;
            setPillStatus(describeNodeStatus(nodeName));
            break;
          }

          case "thinking": {
            const rawText = typeof ev.data.content === "string" ? ev.data.content : "";
            const cleaned = cleanThinkingText(rawText);
            if (!cleaned) break;

            const profile = ev.data.travel_profile as Record<string, unknown> | undefined;
            if (profile && typeof profile.destination === "string" && profile.destination) {
              setDestinationLabel(profile.destination);
            }

            const newStep: TraceStep = {
              id: makeId("think"),
              kind: "thinking",
              title: cleaned,
              status: "done",
            };
            updateTurnById(turnId, (t) => {
              const last = t.traceSteps[t.traceSteps.length - 1];
              if (last && last.title === cleaned) return t;
              return { ...t, traceSteps: [...t.traceSteps, newStep] };
            });
            setPillStatus(cleaned);
            break;
          }

          case "tool_call": {
            const toolName = typeof ev.data.tool_name === "string" ? ev.data.tool_name : "tool";
            const toolCallId =
              typeof ev.data.tool_call_id === "string" ? ev.data.tool_call_id : makeId("tc");
            const args =
              ev.data.arguments && typeof ev.data.arguments === "object"
                ? (ev.data.arguments as Record<string, unknown>)
                : {};
            if (typeof args.city === "string" && args.city.trim()) {
              setDestinationLabel(args.city.trim());
            }

            const title = describeToolCallStart(toolName, args);
            const step: TraceStep = {
              id: makeId("tool"),
              kind: "tool",
              title,
              status: "running",
              toolName,
              toolCallId,
              arguments: args,
              isAmap: isAmapToolName(toolName),
            };
            updateTurnById(turnId, (t) => ({
              ...t,
              traceSteps: [...t.traceSteps, step],
            }));
            setPillStatus(title);
            break;
          }

          case "tool_result": {
            const toolName = typeof ev.data.tool_name === "string" ? ev.data.tool_name : "tool";
            const toolCallId =
              typeof ev.data.tool_call_id === "string" ? ev.data.tool_call_id : "";
            const ok = Boolean(ev.data.ok);
            const durationMs =
              typeof ev.data.duration_ms === "number" ? ev.data.duration_ms : undefined;
            const { title, preview, poiImages } = describeToolResult(
              toolName,
              ev.data.result,
              ok,
            );
            const isAmap = isAmapToolName(toolName);

            updateTurnById(turnId, (t) => {
              let matched = false;
              const nextSteps = t.traceSteps.map((s) => {
                if (toolCallId && s.toolCallId === toolCallId) {
                  matched = true;
                  return {
                    ...s,
                    title,
                    status: (ok ? "done" : "error") as TraceStep["status"],
                    resultPreview: preview,
                    durationMs,
                  };
                }
                return s;
              });
              if (!matched) {
                nextSteps.push({
                  id: makeId("toolres"),
                  kind: "tool",
                  title,
                  status: ok ? "done" : "error",
                  toolName,
                  toolCallId,
                  resultPreview: preview,
                  durationMs,
                  isAmap,
                });
              }
              return {
                ...t,
                amapCallCount: isAmap ? t.amapCallCount + 1 : t.amapCallCount,
                poiImages: { ...t.poiImages, ...poiImages },
                traceSteps: nextSteps,
              };
            });
            setPillStatus(title);
            break;
          }

          case "text_delta": {
            const delta = typeof ev.data.delta === "string" ? ev.data.delta : "";
            if (!delta) break;
            updateTurnById(turnId, (t) => {
              const nextRaw = t.rawContent + delta;
              setPillStatus(inferStreamingPillStatus(nextRaw));
              return { ...t, rawContent: nextRaw };
            });
            break;
          }

          case "text_done": {
            // 若后端在直接续跑完成时返回了合并后的 full_content，则同步保证前后文严丝合缝
            const fullContent =
              typeof ev.data.full_content === "string" ? ev.data.full_content : null;
            if (fullContent) {
              updateTurnById(turnId, (t) => ({ ...t, rawContent: fullContent }));
            }
            break;
          }

          case "run_paused": {
            const serverPartial =
              typeof ev.data.partial_text === "string" ? ev.data.partial_text : null;
            if (serverPartial) {
              updateTurnById(turnId, (t) => ({
                ...t,
                rawContent:
                  serverPartial.length >= t.rawContent.length ? serverPartial : t.rawContent,
              }));
            }
            markPaused();
            break;
          }

          case "error": {
            const errMsg =
              typeof ev.data.message === "string" ? ev.data.message : "生成过程中发生异常";
            setBannerError(errMsg);
            updateTurnById(turnId, (t) => ({
              ...t,
              status: "error",
              errorMessage: errMsg,
            }));
            break;
          }

          case "run_end": {
            const endStatus = typeof ev.data.status === "string" ? ev.data.status : "completed";
            const finalAnswer =
              typeof ev.data.final_answer === "string" ? ev.data.final_answer : null;
            if (endStatus === "paused") {
              const pausedPartial =
                typeof ev.data.partial_text === "string" ? ev.data.partial_text : finalAnswer;
              if (pausedPartial) {
                updateTurnById(turnId, (t) => ({
                  ...t,
                  rawContent:
                    pausedPartial.length >= t.rawContent.length ? pausedPartial : t.rawContent,
                }));
              }
              markPaused();
            } else if (endStatus === "error") {
              streamFinalized = true;
              clearCancelTimer();
              setIsCancelling(false);
              setPhase("completed");
              updateTurnById(turnId, (t) => ({ ...t, status: "error", traceExpanded: false }));
            } else {
              if (finalAnswer) {
                updateTurnById(turnId, (t) => ({
                  ...t,
                  rawContent:
                    finalAnswer.length >= t.rawContent.length ? finalAnswer : t.rawContent,
                }));
              }
              markCompleted();
            }
            break;
          }

          default:
            break;
        }
      };

      try {
        await streamChat({
          payload: {
            session_id: targetSessionId,
            resume_paused: resumePaused,
            ...(message !== undefined ? { message } : {}),
          },
          userId: preferences.userId,
          signal: controller.signal,
          onHeaders: ({ sessionId: srvSid }) => {
            if (srvSid) {
              setSessionId(srvSid);
              sessionIdRef.current = srvSid;
            }
          },
          onEvent: handleEvent,
        });

        if (!streamFinalized) {
          if (cancelRequestedRef.current) {
            markPaused();
          } else {
            markCompleted();
          }
        }
      } catch (err) {
        clearCancelTimer();
        setIsCancelling(false);

        if (
          (err instanceof DOMException && err.name === "AbortError") ||
          cancelRequestedRef.current
        ) {
          markPaused();
          return;
        }

        const msg =
          err instanceof ApiRequestError
            ? err.code === "SESSION_CONCURRENT_CONFLICT"
              ? "当前会话仍有请求在途，请稍候片刻再试。"
              : err.message
            : "无法连接至后端服务，请确认 FastAPI 服务（127.0.0.1:8000）已启动。";

        setBannerError(msg);
        setPhase(resumePaused ? "paused" : "completed");
        updateTurnById(turnId, (t) => ({
          ...t,
          status: resumePaused ? "paused" : "error",
          errorMessage: msg,
          traceExpanded: false,
        }));
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [clearCancelTimer, preferences.userId, updateTurnById],
  );

  // 自动温和滚动至流式输出底部
  useEffect(() => {
    if (phase === "generating") {
      bottomAnchorRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [turns, phase]);

  // 1. 欢迎页发起首轮旅行规划
  const handleStartPlanning = (message: string, budgetHint?: number) => {
    const freshSid = createSessionId();
    setSessionId(freshSid);
    sessionIdRef.current = freshSid;

    const inferredCity = extractCityFromText(message);
    setDestinationLabel(inferredCity ?? "");

    const turnId = makeId("turn");
    const firstTurn: ConversationTurn = {
      id: turnId,
      userMessage: message,
      traceSteps: [],
      traceExpanded: true,
      amapCallCount: 0,
      rawContent: "",
      status: "generating",
      poiImages: {},
      budgetTarget: extractBudgetFromText(message) ?? budgetHint,
    };

    setTurns([firstTurn]);
    void runStreamForTurn({
      turnId,
      targetSessionId: freshSid,
      message,
      resumePaused: false,
    });
  };

  // 2. 点击「暂停」：优先调 POST /api/v1/sessions/{sid}/cancel，并设超时保底中断，确保锁释放
  const handlePause = async () => {
    if (phase !== "generating" || isCancelling) return;
    cancelRequestedRef.current = true;
    setIsCancelling(true);
    setPillStatus("正在保存当前进度...");

    const sid = sessionIdRef.current;

    clearCancelTimer();
    cancelTimerRef.current = window.setTimeout(() => {
      abortRef.current?.abort();
    }, 2500);

    try {
      await cancelSessionRun(sid, "user_clicked_pause");
    } catch {
      // 若弱网或会话尚未落盘，直接 abort 让后端 CancelledError 兜底落盘并释放锁
      abortRef.current?.abort();
    }
  };

  // 3a. 暂停态直接点击「继续生成」（同 session_id + resume_paused: true，不传新文案，原地无损续写）
  const handleResumeDirect = () => {
    if (phase !== "paused" || turns.length === 0) return;
    const activeTurn = turns[turns.length - 1];
    updateTurnById(activeTurn.id, (t) => ({
      ...t,
      status: "generating",
      errorMessage: undefined,
      // 若已开始输出行程正文，继续时保持轨迹紧凑折叠，让行程卡片原地丝滑续写不抖动
      traceExpanded: t.rawContent.trim().length === 0,
    }));

    void runStreamForTurn({
      turnId: activeTurn.id,
      targetSessionId: sessionIdRef.current,
      resumePaused: true,
    });
  };

  // 3b. 暂停态输入补充要求（同 session_id + resume_paused: true + message，保留前文并平滑承接微调）
  const handleResumeWithSupplement = (supplementText: string) => {
    if (phase !== "paused") return;
    const prevTurn = turns[turns.length - 1];
    const inferredCity = extractCityFromText(supplementText);
    if (inferredCity) setDestinationLabel(inferredCity);

    const nextTurnId = makeId("turn");
    const nextTurn: ConversationTurn = {
      id: nextTurnId,
      userMessage: supplementText,
      isSupplementResume: true,
      traceSteps: [],
      traceExpanded: true,
      amapCallCount: 0,
      rawContent: "",
      status: "generating",
      poiImages: prevTurn ? { ...prevTurn.poiImages } : {},
      budgetTarget: extractBudgetFromText(supplementText) ?? prevTurn?.budgetTarget,
    };

    setTurns((prev) => [...prev, nextTurn]);
    void runStreamForTurn({
      turnId: nextTurnId,
      targetSessionId: sessionIdRef.current,
      message: supplementText,
      resumePaused: true,
    });
  };

  // 4. 完成态继续多轮对话
  const handleSendFollowUp = (message: string) => {
    if (phase === "generating") return;
    const prevTurn = turns[turns.length - 1];
    const inferredCity = extractCityFromText(message);
    if (inferredCity) setDestinationLabel(inferredCity);

    const nextTurnId = makeId("turn");
    const nextTurn: ConversationTurn = {
      id: nextTurnId,
      userMessage: message,
      traceSteps: [],
      traceExpanded: true,
      amapCallCount: 0,
      rawContent: "",
      status: "generating",
      poiImages: prevTurn ? { ...prevTurn.poiImages } : {},
      budgetTarget: extractBudgetFromText(message) ?? prevTurn?.budgetTarget,
    };

    setTurns((prev) => [...prev, nextTurn]);
    void runStreamForTurn({
      turnId: nextTurnId,
      targetSessionId: sessionIdRef.current,
      message,
      resumePaused: false,
    });
  };

  // 5. 顶栏「新建对话」一键重置 session_id 并回到欢迎页
  const handleNewChat = () => {
    clearCancelTimer();
    if (phase === "generating") {
      cancelRequestedRef.current = true;
      void cancelSessionRun(sessionIdRef.current, "user_started_new_chat").catch(() => undefined);
      abortRef.current?.abort();
    }
    const freshSid = createSessionId();
    setSessionId(freshSid);
    sessionIdRef.current = freshSid;
    setTurns([]);
    setDestinationLabel("");
    setBannerError(null);
    setIsCancelling(false);
    setPhase("welcome");
  };

  const mainBottomPad = phase === "paused" ? "pb-40" : "pb-28";

  return (
    <div className="min-h-dvh w-full max-w-[430px] mx-auto bg-cream-canvas flex flex-col relative sm:border-x sm:border-warm-border sm:shadow-[0_0_48px_-16px_rgba(24,24,27,0.08)]">
      <Header
        destinationLabel={phase === "welcome" ? undefined : destinationLabel || undefined}
        showNewChat={phase !== "welcome"}
        onOpenPreferences={() => setPrefsOpen(true)}
        onNewChat={handleNewChat}
      />

      {phase === "welcome" ? (
        <WelcomeView preferences={preferences} onStartPlanning={handleStartPlanning} />
      ) : (
        <>
          <main className={`flex-1 px-page-x pt-3 ${mainBottomPad} flex flex-col gap-6`}>
            {turns.map((turn) => (
              <div key={turn.id} className="flex flex-col gap-5">
                {/* 用户提问气泡（右对齐暖浅灰 #F0EFEA） */}
                <section aria-label="用户提问" className="flex justify-end">
                  <div className="max-w-[84%] bg-warm-bubble rounded-bubble rounded-tr-sm px-4 py-3">
                    <p className="font-sans-ui text-body-copy text-charcoal text-pretty">
                      {turn.userMessage}
                    </p>
                  </div>
                </section>

                {/* 去卡片化可折叠「AI 思考与高德查询轨迹」 */}
                <ThinkingTrace
                  steps={turn.traceSteps}
                  amapCallCount={turn.amapCallCount}
                  expanded={turn.traceExpanded}
                  isGenerating={turn.status === "generating"}
                  onToggle={() => handleToggleTrace(turn.id)}
                />

                {/* 杂志感行程流式卡片 / 非结构化 Markdown 兜底 */}
                <ItineraryRenderer
                  rawContent={turn.rawContent}
                  status={turn.status}
                  poiImages={turn.poiImages}
                  budgetTarget={turn.budgetTarget}
                />

                {/* 若发生单轮错误且无流式正文时展示克制提示 */}
                {turn.status === "error" && turn.errorMessage && !turn.rawContent ? (
                  <div className="rounded-card bg-pure-white border border-warm-border px-4 py-3 text-meta-sm text-warm-gray">
                    {turn.errorMessage}
                  </div>
                ) : null}
              </div>
            ))}

            {bannerError ? (
              <div
                role="alert"
                className="rounded-prompt bg-warm-tint border border-warm-border px-3.5 py-2.5 text-meta-sm text-charcoal/85"
              >
                {bannerError}
              </div>
            ) : null}

            <div ref={bottomAnchorRef} />
          </main>

          <FloatingControls
            phase={phase}
            statusText={pillStatus}
            isCancelling={isCancelling}
            onPause={() => void handlePause()}
            onResumeDirect={handleResumeDirect}
            onResumeWithSupplement={handleResumeWithSupplement}
            onSendFollowUp={handleSendFollowUp}
          />
        </>
      )}

      <PreferencesSheet
        open={prefsOpen}
        preferences={preferences}
        onClose={() => setPrefsOpen(false)}
        onSave={handleSavePreferences}
      />
    </div>
  );
}
