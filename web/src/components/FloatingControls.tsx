import { useState } from "react";
import { ArrowUp, Play } from "lucide-react";
import type { AppPhase } from "../types/agent";

interface FloatingControlsProps {
  phase: AppPhase;
  statusText: string;
  isCancelling: boolean;
  onPause: () => void;
  onResumeDirect: () => void;
  onResumeWithSupplement: (text: string) => void;
  onSendFollowUp: (text: string) => void;
}

export function FloatingControls({
  phase,
  statusText,
  isCancelling,
  onPause,
  onResumeDirect,
  onResumeWithSupplement,
  onSendFollowUp,
}: FloatingControlsProps) {
  const [inputText, setInputText] = useState("");

  if (phase === "welcome") {
    return null;
  }

  if (phase === "generating") {
    return (
      <footer className="fixed bottom-4 inset-x-0 z-30 max-w-[430px] mx-auto px-page-x pointer-events-none">
        <div className="pointer-events-auto w-full bg-pure-white/85 backdrop-blur-md border border-warm-border rounded-full pl-4 pr-1.5 py-1.5 shadow-[0_12px_32px_-8px_rgba(24,24,27,0.12)] flex items-center justify-between gap-3">
          <span className="font-sans-ui text-meta-sm text-warm-gray truncate">
            {isCancelling ? "正在保存当前进度..." : statusText}
          </span>

          <button
            type="button"
            disabled={isCancelling}
            onClick={onPause}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-1.5 rounded-full bg-charcoal text-pure-white font-sans-ui text-meta-sm font-medium transition-opacity duration-150 hover:opacity-90 active:scale-95 disabled:opacity-60 shrink-0"
          >
            <span className="w-2 h-2 rounded-[2px] bg-pure-white shrink-0" aria-hidden="true" />
            <span>{isCancelling ? "暂停中" : "暂停"}</span>
          </button>
        </div>
      </footer>
    );
  }

  if (phase === "paused") {
    const handlePausedSubmit = (event: React.FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const cleaned = inputText.trim();
      if (!cleaned) return;
      setInputText("");
      onResumeWithSupplement(cleaned);
    };

    return (
      <footer className="fixed bottom-4 inset-x-0 z-30 max-w-[430px] mx-auto px-page-x flex flex-col gap-2.5 pointer-events-none">
        {/* 已暂停状态毛玻璃条 + 继续生成按钮 */}
        <div className="pointer-events-auto w-full bg-pure-white/85 backdrop-blur-md border border-warm-border rounded-full pl-4 pr-1.5 py-1.5 shadow-[0_12px_32px_-8px_rgba(24,24,27,0.10)] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2 min-w-0">
            <span className="w-1.5 h-1.5 rounded-full bg-forest-green shrink-0" aria-hidden="true" />
            <span className="font-sans-ui text-meta-sm text-warm-gray truncate">
              已暂停 · 进度已保存
            </span>
          </div>

          <button
            type="button"
            onClick={onResumeDirect}
            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-1.5 rounded-full bg-charcoal text-pure-white font-sans-ui text-meta-sm font-medium transition-opacity duration-150 hover:opacity-90 active:scale-95 shrink-0"
          >
            <Play className="w-3 h-3 fill-current" strokeWidth={1.5} aria-hidden="true" />
            <span>继续生成</span>
          </button>
        </div>

        {/* 极简补充要求输入框 */}
        <form
          onSubmit={handlePausedSubmit}
          className="pointer-events-auto w-full bg-pure-white/95 backdrop-blur-md border border-warm-border rounded-full pl-4 pr-1.5 py-1.5 shadow-[0_12px_32px_-8px_rgba(24,24,27,0.10)] flex items-center justify-between gap-2"
        >
          <input
            type="text"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            placeholder="可补充要求，例如：把下午换成室内咖啡馆…"
            className="flex-1 min-w-0 bg-transparent border-0 p-0 font-sans-ui text-meta-sm text-charcoal placeholder:text-warm-gray-light focus:ring-0"
          />
          <button
            type="submit"
            disabled={!inputText.trim()}
            aria-label="发送补充要求并继续"
            className="w-8 h-8 rounded-full bg-warm-bubble text-charcoal hover:bg-charcoal hover:text-pure-white disabled:opacity-50 flex items-center justify-center shrink-0 transition-colors duration-150"
          >
            <ArrowUp className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          </button>
        </form>
      </footer>
    );
  }

  // completed 状态：继续多轮对话微调
  const handleFollowUpSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const cleaned = inputText.trim();
    if (!cleaned) return;
    setInputText("");
    onSendFollowUp(cleaned);
  };

  return (
    <footer className="fixed bottom-4 inset-x-0 z-30 max-w-[430px] mx-auto px-page-x pointer-events-none">
      <form
        onSubmit={handleFollowUpSubmit}
        className="pointer-events-auto w-full bg-pure-white/92 backdrop-blur-md border border-warm-border rounded-full pl-4 pr-1.5 py-1.5 shadow-[0_12px_32px_-8px_rgba(24,24,27,0.10)] flex items-center justify-between gap-2"
      >
        <input
          type="text"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="继续微调行程，例如：把下午换成室内咖啡馆…"
          className="flex-1 min-w-0 bg-transparent border-0 p-0 font-sans-ui text-body-copy text-charcoal placeholder:text-warm-gray-light focus:ring-0"
        />
        <button
          type="submit"
          disabled={!inputText.trim()}
          aria-label="发送"
          className="w-9 h-9 rounded-full bg-charcoal text-pure-white disabled:bg-warm-bubble disabled:text-warm-gray flex items-center justify-center shrink-0 transition-colors duration-150 hover:opacity-90 active:scale-95"
        >
          <ArrowUp className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
        </button>
      </form>
    </footer>
  );
}
