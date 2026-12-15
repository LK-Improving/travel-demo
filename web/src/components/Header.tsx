import { SlidersHorizontal, SquarePen } from "lucide-react";

interface HeaderProps {
  destinationLabel?: string;
  showNewChat: boolean;
  onOpenPreferences: () => void;
  onNewChat: () => void;
}

export function Header({
  destinationLabel,
  showNewChat,
  onOpenPreferences,
  onNewChat,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 bg-cream-canvas/95 backdrop-blur-sm px-page-x pt-4 pb-3 flex items-center justify-between">
      <div className="flex items-baseline gap-2.5 min-w-0">
        <span className="font-editorial text-brand-md text-charcoal tracking-tight shrink-0">
          智游
        </span>
        {destinationLabel ? (
          <>
            <span className="text-warm-gray-light text-meta-sm shrink-0" aria-hidden="true">
              /
            </span>
            <span className="font-sans-ui text-meta-sm text-warm-gray truncate">
              {destinationLabel}
            </span>
          </>
        ) : null}
      </div>

      <div className="flex items-center gap-3 shrink-0">
        <button
          type="button"
          onClick={onOpenPreferences}
          aria-label="偏好设置"
          title="偏好设置"
          className="p-1.5 text-charcoal/80 hover:text-charcoal transition-colors duration-150"
        >
          <SlidersHorizontal className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
        </button>

        {showNewChat ? (
          <button
            type="button"
            onClick={onNewChat}
            aria-label="新建对话"
            title="新建对话"
            className="p-1.5 text-charcoal/80 hover:text-charcoal transition-colors duration-150"
          >
            <SquarePen className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          </button>
        ) : null}
      </div>
    </header>
  );
}
