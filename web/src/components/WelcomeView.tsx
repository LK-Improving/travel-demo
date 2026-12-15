import { useEffect, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, MapPin } from "lucide-react";
import type { UserPreferences } from "../types/agent";

const BUDGET_OPTIONS = ["¥1000内", "¥2000左右", "¥3000+"] as const;

const PREF_OPTIONS = ["艺术看展", "地道小吃", "自然慢游", "Citywalk", "亲子休闲"] as const;

const INSPIRATION_PROMPTS = [
  "周末两天成都逛吃，预算1500，不吃太辣",
  "大理3天2晚洱海慢游，预算2500，想住海景民宿",
] as const;

interface WelcomeViewProps {
  preferences: UserPreferences;
  onStartPlanning: (message: string, budgetHint?: number) => void;
}

function parseBudgetHint(label: string): number | undefined {
  const match = label.match(/(\d{3,5})/);
  return match ? Number.parseInt(match[1], 10) : undefined;
}

export function WelcomeView({ preferences, onStartPlanning }: WelcomeViewProps) {
  const [destination, setDestination] = useState(preferences.defaultDestination);
  const [budget, setBudget] = useState(preferences.defaultBudget);
  const [selectedPrefs, setSelectedPrefs] = useState<string[]>(preferences.defaultPreferences);
  const [chatInput, setChatInput] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDestination(preferences.defaultDestination);
    setBudget(preferences.defaultBudget);
    setSelectedPrefs(preferences.defaultPreferences);
  }, [preferences]);

  const togglePreference = (tag: string) => {
    setSelectedPrefs((prev) =>
      prev.includes(tag) ? prev.filter((item) => item !== tag) : [...prev, tag],
    );
  };

  const buildPromptFromConditions = (): string => {
    const destClean = destination.trim().replace(/\s*[·•]\s*/g, "") || "杭州3天2晚";
    const budgetClean = budget.replace("¥", "");
    const parts: string[] = [destClean, `预算${budgetClean}`];
    if (selectedPrefs.length > 0) {
      parts.push(`喜欢${selectedPrefs.join("和")}`);
    }
    if (preferences.paceNote.trim()) {
      parts.push(preferences.paceNote.trim());
    }
    return `${parts.join("，")}。`;
  };

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const typed = chatInput.trim();
    if (typed) {
      onStartPlanning(typed, parseBudgetHint(typed) ?? parseBudgetHint(budget));
      return;
    }
    const assembled = buildPromptFromConditions();
    onStartPlanning(assembled, parseBudgetHint(budget));
  };

  const handleSelectInspiration = (prompt: string) => {
    setChatInput(prompt);
    inputRef.current?.focus();
  };

  return (
    <>
      <main className="flex-1 px-page-x pt-8 pb-28 flex flex-col gap-7">
        {/* 欢迎导语 */}
        <section aria-label="欢迎导语" className="flex flex-col gap-2.5 pt-2">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-forest-green shrink-0" aria-hidden="true" />
            <span className="font-mono-num text-label-xs text-forest-green tracking-wider uppercase">
              AI Travel Concierge
            </span>
          </div>
          <h1 className="font-editorial text-hero-serif text-charcoal text-balance">
            下一站，想去哪儿？
          </h1>
          <p className="font-sans-ui text-body-copy text-warm-gray text-balance">
            告诉我城市、预算与偏好，结合高德实时天气与路线为你定制
          </p>
        </section>

        {/* 快捷条件设定卡片 */}
        <section aria-label="快捷条件设定">
          <div className="w-full bg-pure-white rounded-card border border-warm-border p-card-pad shadow-[0_8px_28px_-10px_rgba(24,24,27,0.05)] flex flex-col gap-5">
            {/* 目的地与天数 */}
            <div className="flex flex-col gap-2 pb-4 border-b border-warm-border">
              <label htmlFor="dest-input" className="font-sans-ui text-meta-sm text-warm-gray">
                目的地与天数
              </label>
              <div className="flex items-center justify-between gap-3">
                <input
                  id="dest-input"
                  type="text"
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                  placeholder="例如：杭州 · 3天2晚"
                  className="w-full bg-transparent border-0 p-0 font-sans-ui text-body-copy font-medium text-charcoal placeholder:text-warm-gray-light focus:ring-0"
                />
                <MapPin
                  className="w-4 h-4 text-warm-gray-light shrink-0"
                  strokeWidth={1.5}
                  aria-hidden="true"
                />
              </div>
            </div>

            {/* 人均预算单选胶囊 */}
            <div className="flex flex-col gap-2.5 pb-4 border-b border-warm-border">
              <span className="font-sans-ui text-meta-sm text-warm-gray">人均预算</span>
              <div
                role="radiogroup"
                aria-label="人均预算"
                className="flex flex-wrap items-center gap-2"
              >
                {BUDGET_OPTIONS.map((option) => {
                  const selected = budget === option;
                  return (
                    <button
                      key={option}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      onClick={() => setBudget(option)}
                      className={
                        selected
                          ? "px-3.5 py-1.5 rounded-full bg-charcoal text-pure-white font-mono-num text-meta-sm transition-colors duration-150"
                          : "px-3.5 py-1.5 rounded-full bg-warm-bubble text-charcoal hover:bg-warm-border font-mono-num text-meta-sm transition-colors duration-150"
                      }
                    >
                      {option}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 个人喜好多选标签 */}
            <div className="flex flex-col gap-2.5">
              <span className="font-sans-ui text-meta-sm text-warm-gray">个人喜好（可多选）</span>
              <div className="flex flex-wrap items-center gap-2">
                {PREF_OPTIONS.map((tag) => {
                  const active = selectedPrefs.includes(tag);
                  return (
                    <button
                      key={tag}
                      type="button"
                      aria-pressed={active}
                      onClick={() => togglePreference(tag)}
                      className={
                        active
                          ? "px-3 py-1.5 rounded-full border border-forest-green bg-forest-tint text-forest-green font-sans-ui text-meta-sm transition-colors duration-150"
                          : "px-3 py-1.5 rounded-full border border-warm-border bg-pure-white text-warm-gray hover:text-charcoal font-sans-ui text-meta-sm transition-colors duration-150"
                      }
                    >
                      {tag}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {/* 灵感快捷提问 */}
        <section aria-label="灵感快捷提问" className="flex flex-col gap-2.5">
          <span className="font-sans-ui text-meta-sm text-warm-gray px-1">试试这样问</span>

          {INSPIRATION_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              onClick={() => handleSelectInspiration(prompt)}
              className="w-full text-left bg-warm-tint hover:bg-warm-bubble rounded-prompt px-4 py-3 flex items-center justify-between gap-3 transition-colors duration-150"
            >
              <span className="font-sans-ui text-meta-sm text-charcoal text-balance">{prompt}</span>
              <ArrowUpRight
                className="w-4 h-4 text-warm-gray shrink-0"
                strokeWidth={1.5}
                aria-hidden="true"
              />
            </button>
          ))}
        </section>
      </main>

      {/* 底部悬浮圆角输入条 */}
      <footer className="fixed bottom-4 inset-x-0 z-30 max-w-[430px] mx-auto px-page-x pointer-events-none">
        <form
          onSubmit={handleSubmit}
          className="pointer-events-auto w-full bg-pure-white/90 backdrop-blur-md border border-warm-border rounded-full pl-4 pr-1.5 py-1.5 shadow-[0_12px_32px_-8px_rgba(24,24,27,0.10)] flex items-center justify-between gap-2"
        >
          <input
            ref={inputRef}
            type="text"
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            placeholder="输入旅行想法，或直接生成..."
            className="flex-1 min-w-0 bg-transparent border-0 p-0 font-sans-ui text-body-copy text-charcoal placeholder:text-warm-gray-light focus:ring-0"
          />
          <button
            type="submit"
            aria-label="发送并生成行程"
            className="w-9 h-9 rounded-full bg-charcoal text-pure-white flex items-center justify-center shrink-0 transition-opacity duration-150 hover:opacity-90 active:scale-95"
          >
            <ArrowUp className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          </button>
        </form>
      </footer>
    </>
  );
}
