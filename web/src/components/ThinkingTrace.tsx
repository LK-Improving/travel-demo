import { useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import type { TraceStep } from "../types/agent";

interface ThinkingTraceProps {
  steps: TraceStep[];
  amapCallCount: number;
  expanded: boolean;
  isGenerating: boolean;
  onToggle: () => void;
}

export function ThinkingTrace({
  steps,
  amapCallCount,
  expanded,
  isGenerating,
  onToggle,
}: ThinkingTraceProps) {
  const [selectedStepId, setSelectedStepId] = useState<string | null>(null);

  if (steps.length === 0 && !isGenerating) {
    return null;
  }

  return (
    <section aria-label="AI 思考轨迹" className="flex flex-col gap-3">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="w-full flex items-center justify-between gap-2 text-left py-0.5 group"
      >
        <div className="flex items-center gap-2.5 min-w-0">
          {isGenerating ? (
            <span
              className="relative flex items-center justify-center w-3 h-3 shrink-0"
              aria-hidden="true"
            >
              <span className="absolute w-2.5 h-2.5 rounded-full bg-forest-green/35 animate-forest-breathe" />
              <span className="relative w-1.5 h-1.5 rounded-full bg-forest-green" />
            </span>
          ) : (
            <span
              className="w-1.5 h-1.5 rounded-full bg-forest-green shrink-0"
              aria-hidden="true"
            />
          )}

          {isGenerating ? (
            <span className="font-sans-ui text-meta-sm font-medium text-charcoal truncate">
              {amapCallCount > 0 ? (
                <>
                  正在规划行程 · 已调用{" "}
                  <span className="font-mono-num tabular-nums">{amapCallCount}</span> 项高德实时数据
                </>
              ) : (
                "正在规划行程 · 正在分析需求与高德数据"
              )}
            </span>
          ) : (
            <span className="font-sans-ui text-meta-sm text-warm-gray truncate">
              {amapCallCount > 0 ? (
                <>
                  已完成{" "}
                  <span className="font-mono-num text-charcoal tabular-nums">{amapCallCount}</span>{" "}
                  项高德实时查询
                </>
              ) : (
                "已完成思考轨迹"
              )}
            </span>
          )}
        </div>

        {expanded ? (
          <ChevronUp
            className="w-4 h-4 text-warm-gray shrink-0 transition-transform duration-150"
            strokeWidth={1.5}
            aria-hidden="true"
          />
        ) : (
          <ChevronDown
            className="w-4 h-4 text-warm-gray shrink-0 transition-transform duration-150"
            strokeWidth={1.5}
            aria-hidden="true"
          />
        )}
      </button>

      {expanded && steps.length > 0 ? (
        <div className="pl-1.5">
          <ol className="relative border-l border-warm-border pl-4 flex flex-col gap-2.5 py-0.5">
            {steps.map((step, index) => {
              const isLatestActive = isGenerating && index === steps.length - 1;
              const isInspectable = step.kind === "tool" && (step.arguments || step.resultPreview);
              const isInspected = selectedStepId === step.id;

              return (
                <li key={step.id} className="min-w-0">
                  {isInspectable ? (
                    <button
                      type="button"
                      onClick={() =>
                        setSelectedStepId((prev) => (prev === step.id ? null : step.id))
                      }
                      className="w-full text-left group"
                    >
                      <p
                        className={
                          isLatestActive
                            ? "font-sans-ui text-meta-sm text-charcoal/85 tabular-nums text-balance"
                            : "font-sans-ui text-meta-sm text-warm-gray group-hover:text-charcoal transition-colors duration-150 tabular-nums text-balance"
                        }
                      >
                        {step.title}
                        <span className="ml-1.5 text-label-xs text-warm-gray-light">
                          {isInspected ? "收起详情" : "详情"}
                        </span>
                      </p>
                    </button>
                  ) : (
                    <p
                      className={
                        isLatestActive
                          ? "font-sans-ui text-meta-sm text-charcoal/85 tabular-nums text-balance"
                          : "font-sans-ui text-meta-sm text-warm-gray tabular-nums text-balance"
                      }
                    >
                      {step.title}
                    </p>
                  )}

                  {isInspectable && isInspected ? (
                    <div className="mt-1.5 rounded-thumb bg-warm-tint/75 border border-warm-border px-3 py-2 flex flex-col gap-1">
                      <div className="flex items-center justify-between gap-2 text-label-xs text-warm-gray">
                        <span className="font-mono-num text-charcoal">{step.toolName}</span>
                        {typeof step.durationMs === "number" ? (
                          <span className="font-mono-num tabular-nums">{step.durationMs}ms</span>
                        ) : null}
                      </div>
                      {step.arguments && Object.keys(step.arguments).length > 0 ? (
                        <p className="font-mono-num text-label-xs text-warm-gray break-all">
                          入参：{JSON.stringify(step.arguments)}
                        </p>
                      ) : null}
                      {step.resultPreview ? (
                        <p className="font-sans-ui text-label-xs text-charcoal/80 text-pretty">
                          摘要：{step.resultPreview}
                        </p>
                      ) : null}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </div>
      ) : null}
    </section>
  );
}
