import { useEffect, useState } from "react";
import { X } from "lucide-react";
import type { UserPreferences } from "../types/agent";

const BUDGET_CHOICES = ["¥1000内", "¥2000左右", "¥3000+"] as const;
const PREF_CHOICES = ["艺术看展", "地道小吃", "自然慢游", "Citywalk", "亲子休闲"] as const;

interface PreferencesSheetProps {
  open: boolean;
  preferences: UserPreferences;
  onClose: () => void;
  onSave: (next: UserPreferences) => void;
}

export function PreferencesSheet({
  open,
  preferences,
  onClose,
  onSave,
}: PreferencesSheetProps) {
  const [draft, setDraft] = useState<UserPreferences>(preferences);

  useEffect(() => {
    if (open) {
      setDraft(preferences);
    }
  }, [open, preferences]);

  if (!open) return null;

  const togglePref = (tag: string) => {
    setDraft((prev) => ({
      ...prev,
      defaultPreferences: prev.defaultPreferences.includes(tag)
        ? prev.defaultPreferences.filter((p) => p !== tag)
        : [...prev.defaultPreferences, tag],
    }));
  };

  const handleSave = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSave({
      ...draft,
      defaultDestination: draft.defaultDestination.trim() || "杭州 · 3天2晚",
      paceNote: draft.paceNote.trim(),
      userId: draft.userId.trim() || "local_guest",
    });
    onClose();
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-charcoal/25 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="旅行偏好设置"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[430px] bg-cream-canvas rounded-t-[24px] border-t border-warm-border p-card-pad pb-7 shadow-[0_-16px_40px_-12px_rgba(24,24,27,0.14)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-4 border-b border-warm-border">
          <div className="flex flex-col gap-0.5">
            <span className="font-mono-num text-label-xs text-forest-green uppercase tracking-wider">
              Preferences
            </span>
            <h2 className="font-editorial text-editorial-lg text-charcoal">长期旅行偏好</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭偏好设置"
            className="p-1.5 text-warm-gray hover:text-charcoal transition-colors duration-150"
          >
            <X className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSave} className="pt-4 flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="pref-budget" className="font-sans-ui text-meta-sm text-warm-gray">
              常用人均预算
            </label>
            <div id="pref-budget" className="flex flex-wrap gap-2">
              {BUDGET_CHOICES.map((opt) => {
                const active = draft.defaultBudget === opt;
                return (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setDraft((p) => ({ ...p, defaultBudget: opt }))}
                    className={
                      active
                        ? "px-3.5 py-1.5 rounded-full bg-charcoal text-pure-white font-mono-num text-meta-sm"
                        : "px-3.5 py-1.5 rounded-full bg-warm-bubble text-charcoal font-mono-num text-meta-sm"
                    }
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <span className="font-sans-ui text-meta-sm text-warm-gray">偏好主题</span>
            <div className="flex flex-wrap gap-2">
              {PREF_CHOICES.map((tag) => {
                const active = draft.defaultPreferences.includes(tag);
                return (
                  <button
                    key={tag}
                    type="button"
                    onClick={() => togglePref(tag)}
                    className={
                      active
                        ? "px-3 py-1.5 rounded-full border border-forest-green bg-forest-tint text-forest-green font-sans-ui text-meta-sm"
                        : "px-3 py-1.5 rounded-full border border-warm-border bg-pure-white text-warm-gray font-sans-ui text-meta-sm"
                    }
                  >
                    {tag}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="pref-pace" className="font-sans-ui text-meta-sm text-warm-gray">
              节奏与饮食备注（自动拼入快捷需求）
            </label>
            <input
              id="pref-pace"
              type="text"
              value={draft.paceNote}
              onChange={(e) => setDraft((p) => ({ ...p, paceNote: e.target.value }))}
              placeholder="例如：节奏舒缓些、不吃太辣"
              className="w-full rounded-prompt bg-pure-white border border-warm-border px-3.5 py-2 font-sans-ui text-body-copy text-charcoal placeholder:text-warm-gray-light"
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <label htmlFor="pref-uid" className="font-sans-ui text-meta-sm text-warm-gray">
              旅人记忆 ID（用于后端长期记忆隔离）
            </label>
            <input
              id="pref-uid"
              type="text"
              value={draft.userId}
              onChange={(e) => setDraft((p) => ({ ...p, userId: e.target.value }))}
              placeholder="local_guest"
              className="w-full rounded-prompt bg-pure-white border border-warm-border px-3.5 py-2 font-mono-num text-meta-sm text-charcoal placeholder:text-warm-gray-light"
            />
          </div>

          <button
            type="submit"
            className="mt-1 w-full py-2.5 rounded-full bg-charcoal text-pure-white font-sans-ui text-body-copy font-medium hover:opacity-90 active:scale-[0.99] transition-all duration-150"
          >
            保存偏好
          </button>
        </form>
      </div>
    </div>
  );
}
