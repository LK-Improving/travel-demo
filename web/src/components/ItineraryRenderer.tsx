import { useMemo, useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { parseItineraryContent } from "../utils/itineraryParser";

function MarkdownReply({ content }: { content: string }) {
  return (
    <Markdown
      skipHtml
      remarkPlugins={[remarkGfm]}
      components={{
        table: ({ children }) => (
          <div role="region" aria-label="行程表格" tabIndex={0} className="w-full min-w-0 overflow-x-auto rounded-xl border border-warm-border">
            <table className="w-full text-left text-meta-sm tabular-nums [&_th]:bg-forest-green/10 [&_th]:text-forest-green [&_th]:p-3 [&_th]:whitespace-nowrap [&_td]:p-3 [&_td]:border-t [&_td]:border-warm-border [&_td]:min-w-24 [&_td]:align-top">
              {children}
            </table>
          </div>
        ),
        img: ({ alt }) => <>{alt}</>,
      }}
    >
      {content}
    </Markdown>
  );
}

interface StopThumbnailProps {
  src?: string;
  alt: string;
}

/**
 * 56x56 圆角缩略图优雅降级组件：
 * 仅在存在有效 URL 且图片加载成功时展示；缺失或加载失败时彻底移除占位，让左侧文字自然撑满，杜绝裂图。
 */
function StopThumbnail({ src, alt }: StopThumbnailProps) {
  const [failed, setFailed] = useState(false);

  if (!src || failed) {
    return null;
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className="w-14 h-14 rounded-thumb object-cover border border-warm-border shrink-0"
    />
  );
}

function StreamingCursor() {
  return (
    <span
      className="inline-block w-0.5 h-3.5 bg-charcoal ml-1 align-middle animate-blink-charcoal"
      aria-hidden="true"
    />
  );
}

interface ItineraryRendererProps {
  rawContent: string;
  status: "generating" | "paused" | "completed" | "error";
  poiImages: Record<string, string>;
  budgetTarget?: number;
}

export function ItineraryRenderer({
  rawContent,
  status,
  poiImages,
  budgetTarget,
}: ItineraryRendererProps) {
  const content = rawContent.replace(/([。！？；…])[^\S\r\n]*(?=#{2,3}[ \t]+)/gu, "$1\n\n");
  const parsed = useMemo(
    () => parseItineraryContent(content, { poiImages, budgetTarget }),
    [content, poiImages, budgetTarget],
  );

  const isStreaming = status === "generating";
  const isPaused = status === "paused";

  if (!rawContent.trim()) {
    return null;
  }

  // 遇到表格或卡片无法表达的小标题时整段交给 GFM，保留混排顺序。
  const hasTable = /^.*\|.*\r?\n[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\||$)/m.test(content);
  const hasExtraHeading = /^#{2,3}[ \t]+(?!Day\s*\d|第[一二三四五六七\d]+天|分项预算|预算估算|预算汇总|预算明细|费用估算)/im.test(content);
  if (hasTable || hasExtraHeading) {
    return (
      <section aria-label="行程回复卡片" className="min-w-0 w-full">
        <article className="min-w-0 bg-pure-white rounded-card border border-warm-border p-card-pad flex flex-col gap-3 text-body-copy text-charcoal [overflow-wrap:anywhere] [&_h2]:font-editorial [&_h2]:text-editorial-lg [&_h3]:font-semibold [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-5 [&_ol]:pl-5 [&_li]:my-1">
          <MarkdownReply content={content} />
          {isStreaming && <StreamingCursor />}
        </article>
      </section>
    );
  }

  // 非结构化回答（纯天气查询、闲聊、兜底提示或刚输出首段导语尚未出现 Day 标题）
  if (!parsed.hasStructuredDays) {
    return (
      <section aria-label="行程回复卡片">
        <article className="w-full bg-pure-white rounded-card border border-warm-border p-card-pad shadow-[0_8px_28px_-10px_rgba(24,24,27,0.06)] flex flex-col gap-2.5">
          {parsed.fallbackBlocks.map((block, idx) => {
            const isLast = idx === parsed.fallbackBlocks.length - 1;
            if (block.kind === "heading") {
              return (
                <h2
                  key={`fb-${idx}`}
                  className="font-editorial text-editorial-lg text-charcoal text-balance"
                >
                  {block.text}
                  {isStreaming && isLast ? <StreamingCursor /> : null}
                </h2>
              );
            }
            if (block.kind === "bullet") {
              return (
                <p
                  key={`fb-${idx}`}
                  className="font-sans-ui text-body-copy text-charcoal/90 text-pretty pl-3 relative before:content-[''] before:absolute before:left-0 before:top-[9px] before:w-1 before:h-1 before:rounded-full before:bg-forest-green"
                >
                  {block.label ? (
                    <span className="font-medium text-charcoal">{block.label}：</span>
                  ) : null}
                  <span>{block.text}</span>
                  {isStreaming && isLast ? <StreamingCursor /> : null}
                </p>
              );
            }
            return (
              <p key={`fb-${idx}`} className="font-sans-ui text-body-copy text-charcoal text-pretty">
                {block.text}
                {isStreaming && isLast ? <StreamingCursor /> : null}
              </p>
            );
          })}
        </article>
      </section>
    );
  }

  const showPausedBudgetFooterOnLastDay =
    !parsed.budget &&
    (isPaused || parsed.estimatedTotalSoFar !== undefined) &&
    (parsed.estimatedTotalSoFar !== undefined || budgetTarget !== undefined);

  return (
    <section aria-label="行程流式卡片" className="flex flex-col gap-3.5">
      {/* 极简总览摘要条（去冗余边框，仅展示高德天气/长期记忆/微调说明） */}
      {parsed.overviewMeta.length > 0 ? (
        <div className="px-1 flex flex-col gap-1">
          {parsed.overviewMeta.slice(0, 3).map((line, idx) => (
            <p key={`meta-${idx}`} className="font-sans-ui text-meta-sm text-warm-gray text-pretty">
              {line}
            </p>
          ))}
        </div>
      ) : null}

      {/* 每日杂志感纯白卡片 */}
      {parsed.days.map((day, dayIdx) => {
        const isLastDay = dayIdx === parsed.days.length - 1;
        const isActivelyStreamingDay = isStreaming && isLastDay && !parsed.budget;

        return (
          <article
            key={day.id}
            className="w-full bg-pure-white rounded-card border border-warm-border p-card-pad shadow-[0_8px_28px_-10px_rgba(24,24,27,0.06)] flex flex-col"
          >
            {/* 杂志风卡片头：眉标显示 DAY 01，下方衬线标题仅展示干净主题名避免重复 */}
            <header className="pb-4 flex flex-col gap-1.5">
              <div className="flex items-center gap-2">
                <span
                  className="w-1.5 h-1.5 rounded-full bg-forest-green shrink-0"
                  aria-hidden="true"
                />
                <span className="font-mono-num text-meta-sm text-forest-green uppercase tracking-wider">
                  {day.eyebrow}
                </span>
              </div>
              <h2 className="font-editorial text-editorial-lg text-charcoal text-balance">
                {day.themeTitle}
                {isActivelyStreamingDay && day.stops.length === 0 && day.notes.length === 0 ? (
                  <StreamingCursor />
                ) : null}
              </h2>
              {day.subtitle || day.estimatedDayCost !== undefined ? (
                <p className="font-sans-ui text-meta-sm text-warm-gray tabular-nums">
                  {day.subtitle ? <span>{day.subtitle}</span> : null}
                  {day.subtitle && day.estimatedDayCost !== undefined ? " · " : null}
                  {day.estimatedDayCost !== undefined ? (
                    <>
                      点位预估{" "}
                      <span className="font-mono-num text-charcoal">
                        ¥{day.estimatedDayCost.toLocaleString()}
                      </span>
                    </>
                  ) : null}
                </p>
              ) : null}
            </header>

            {/* 时间轴点位列表 */}
            {day.stops.length > 0 ? (
              <div className="flex flex-col">
                {day.stops.map((stop, stopIdx) => {
                  const isLastStop =
                    isActivelyStreamingDay &&
                    stopIdx === day.stops.length - 1 &&
                    day.notes.length === 0;
                  return (
                    <div
                      key={stop.id}
                      className="py-4 border-t border-warm-border flex items-start justify-between gap-3"
                    >
                      <div className="flex items-start gap-2.5 flex-1 min-w-0">
                        <span className="font-mono-num text-mono-time text-warm-gray tabular-nums pt-0.5 shrink-0">
                          {stop.time}
                        </span>
                        <div className="flex flex-col gap-1 flex-1 min-w-0">
                          <h3 className="font-sans-ui text-item-title text-charcoal text-pretty">
                            {stop.title}
                            {isLastStop && !stop.meta ? <StreamingCursor /> : null}
                          </h3>
                          {stop.meta ? (
                            <p className="font-sans-ui text-meta-sm text-warm-gray text-pretty tabular-nums">
                              {stop.meta}
                              {isLastStop ? <StreamingCursor /> : null}
                            </p>
                          ) : null}
                        </div>
                      </div>

                      <StopThumbnail src={stop.imageUrl} alt={stop.title} />
                    </div>
                  );
                })}
              </div>
            ) : null}

            {/* 无时间点前缀的补充要点 */}
            {day.notes.length > 0 ? (
              <div className="flex flex-col gap-2 pt-3 border-t border-warm-border">
                {day.notes.map((note, noteIdx) => {
                  const isLastNote = isActivelyStreamingDay && noteIdx === day.notes.length - 1;
                  return (
                    <p
                      key={`${day.id}-note-${noteIdx}`}
                      className="font-sans-ui text-meta-sm text-charcoal/85 text-pretty tabular-nums"
                    >
                      {note}
                      {isLastNote ? <StreamingCursor /> : null}
                    </p>
                  );
                })}
              </div>
            ) : null}

            {/* 暂停态克制纯文本预算小结（保留已生成半截进度与当前预估/剩余预算） */}
            {isLastDay && showPausedBudgetFooterOnLastDay ? (
              <footer className="pt-3 border-t border-warm-border flex items-center justify-between">
                <p className="font-sans-ui text-meta-sm text-warm-gray tabular-nums">
                  {parsed.estimatedTotalSoFar !== undefined ? (
                    <>
                      当前预估花费{" "}
                      <span className="font-mono-num text-charcoal">
                        ¥{parsed.estimatedTotalSoFar.toLocaleString()}
                      </span>
                    </>
                  ) : (
                    "已暂存当前生成进度"
                  )}
                  {parsed.remainingSoFar !== undefined ? (
                    <>
                      {" · 剩余预算 "}
                      <span className="font-mono-num text-forest-green">
                        ¥{parsed.remainingSoFar.toLocaleString()}
                      </span>
                    </>
                  ) : null}
                </p>
              </footer>
            ) : null}
          </article>
        );
      })}

      {/* 分项预算估算杂志卡片 */}
      {parsed.budget ? (
        <article className="w-full bg-pure-white rounded-card border border-warm-border p-card-pad shadow-[0_8px_28px_-10px_rgba(24,24,27,0.06)] flex flex-col">
          <header className="pb-3.5 flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <span
                className="w-1.5 h-1.5 rounded-full bg-forest-green shrink-0"
                aria-hidden="true"
              />
              <span className="font-mono-num text-meta-sm text-forest-green uppercase tracking-wider">
                Budget
              </span>
            </div>
            <h2 className="font-editorial text-editorial-lg text-charcoal">分项预算估算</h2>
          </header>

          <div className="flex flex-col">
            {parsed.budget.rows.map((row, idx) => (
              <div
                key={`budget-${idx}`}
                className="py-2.5 border-t border-warm-border flex items-baseline justify-between gap-3"
              >
                <div className="min-w-0">
                  <span className="font-sans-ui text-body-copy text-charcoal">{row.label}</span>
                  {row.detail ? (
                    <p className="font-sans-ui text-meta-sm text-warm-gray truncate">
                      {row.detail}
                    </p>
                  ) : null}
                </div>
                {row.amount ? (
                  <span className="font-mono-num text-body-copy text-charcoal tabular-nums shrink-0">
                    {row.amount}
                  </span>
                ) : null}
              </div>
            ))}
          </div>

          {parsed.budget.totalEstimated !== undefined || parsed.budget.summaryLine ? (
            <footer className="pt-3 mt-1 border-t border-warm-border flex items-center justify-between gap-2">
              {parsed.budget.totalEstimated !== undefined ? (
                <p className="font-sans-ui text-meta-sm text-warm-gray tabular-nums">
                  预估总花费{" "}
                  <span className="font-mono-num text-charcoal font-medium">
                    ¥{parsed.budget.totalEstimated.toLocaleString()}
                  </span>
                  {parsed.budget.remainingBudget !== undefined ? (
                    <>
                      {" · 剩余预算 "}
                      <span className="font-mono-num text-forest-green font-medium">
                        ¥{parsed.budget.remainingBudget.toLocaleString()}
                      </span>
                    </>
                  ) : null}
                  {isStreaming ? <StreamingCursor /> : null}
                </p>
              ) : (
                <p className="font-sans-ui text-meta-sm text-warm-gray tabular-nums">
                  {parsed.budget.summaryLine}
                  {isStreaming ? <StreamingCursor /> : null}
                </p>
              )}
            </footer>
          ) : null}
        </article>
      ) : null}
    </section>
  );
}
