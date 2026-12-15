export interface ItineraryStop {
  id: string;
  time: string;
  title: string;
  meta: string;
  estimatedCost?: number;
  imageUrl?: string;
}

export interface DayCardData {
  id: string;
  dayNumber: string; // e.g. "01"
  eyebrow: string; // e.g. "DAY 01"
  themeTitle: string; // Clean title WITHOUT duplicate "Day 1 ·" prefix
  subtitle: string;
  estimatedDayCost?: number;
  stops: ItineraryStop[];
  notes: string[];
}

export interface BudgetRow {
  label: string;
  amount: string;
  detail: string;
}

export interface BudgetSummaryData {
  rows: BudgetRow[];
  totalEstimated?: number;
  remainingBudget?: number;
  summaryLine?: string;
}

export interface ParsedItinerary {
  hasStructuredDays: boolean;
  overviewTitle?: string;
  overviewMeta: string[];
  days: DayCardData[];
  budget?: BudgetSummaryData;
  estimatedTotalSoFar?: number;
  remainingSoFar?: number;
  fallbackBlocks: FallbackBlock[];
}

export type FallbackBlock =
  | { kind: "heading"; text: string }
  | { kind: "bullet"; label?: string; text: string }
  | { kind: "paragraph"; text: string };

const CN_DIGIT_MAP: Record<string, number> = {
  一: 1,
  二: 2,
  三: 3,
  四: 4,
  五: 5,
  六: 6,
  七: 7,
};

function stripInlineMarkdown(text: string): string {
  return text
    .replace(/!\[[^\]]*\]\([^)]+\)/g, "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/\*\*/g, "")
    .replace(/`/g, "")
    .trim();
}

function extractInlineImageUrl(line: string): string | undefined {
  const match = line.match(/!\[[^\]]*\]\((https?:\/\/[^)\s]+)\)/i);
  return match ? match[1] : undefined;
}

function parseCostNumber(text: string): number | undefined {
  const m = text.match(/[¥￥]\s*([\d,]+)/);
  if (!m) return undefined;
  const num = Number.parseInt(m[1].replace(/,/g, ""), 10);
  return Number.isFinite(num) ? num : undefined;
}

function matchDayHeading(rawLine: string): {
  dayNum: number;
  themeTitle: string;
  subtitle: string;
} | null {
  const cleaned = stripInlineMarkdown(rawLine.replace(/^#{1,6}\s*/, "")).trim();
  if (!cleaned) return null;

  // 匹配 "Day 1 · 西湖艺术与烟火气（雨天室内优先）" / "Day 1: ..." / "第1天 ..."
  let match = cleaned.match(/^Day\s*0?(\d+)\s*(?:[·•:：\-—|]\s*)?(.*)$/i);
  let dayNum = 0;
  let rest = "";

  if (match) {
    dayNum = Number.parseInt(match[1], 10);
    rest = match[2] ?? "";
  } else {
    match = cleaned.match(/^第\s*([一二三四五六七\d]+)\s*天\s*(?:[·•:：\-—|]\s*)?(.*)$/);
    if (!match) return null;
    const rawNum = match[1];
    dayNum = CN_DIGIT_MAP[rawNum] ?? Number.parseInt(rawNum, 10);
    rest = match[2] ?? "";
  }

  if (!Number.isFinite(dayNum) || dayNum <= 0) return null;

  // 提取括号内副标题（如 "雨天室内优先"），主标题彻底去除 "Day N" 前缀避免与眉标重复
  let subtitle = "";
  let themeTitle = rest.trim();
  const parenMatch = themeTitle.match(/^(.*?)[（(]([^）)]+)[）)]\s*$/);
  if (parenMatch) {
    themeTitle = parenMatch[1].trim();
    subtitle = parenMatch[2].trim();
  }

  // 再做一次兜底清理，防止出现 "Day 1 · Day 1" 重复
  themeTitle = themeTitle.replace(/^Day\s*0?\d+\s*[·•:：\-—]?\s*/i, "").trim();
  if (!themeTitle) {
    themeTitle = subtitle || `行程安排`;
    if (themeTitle === subtitle) subtitle = "";
  }

  return { dayNum, themeTitle, subtitle };
}

function isBudgetHeading(rawLine: string): boolean {
  const cleaned = stripInlineMarkdown(rawLine.replace(/^#{1,6}\s*/, "")).trim();
  return /^(?:分项预算估算|分项预算|预算估算|预算汇总|预算明细|费用估算)/.test(cleaned);
}

function parseTimelineStop(
  rawLine: string,
  index: number,
  poiImages: Record<string, string>,
): ItineraryStop | null {
  const inlineImg = extractInlineImageUrl(rawLine);
  const withoutBullet = rawLine.replace(/^\s*[-*•]\s+/, "").trim();
  const cleaned = stripInlineMarkdown(withoutBullet);

  // 匹配 "09:30 中国美术学院美术馆 — 免费预约..." 或 "09:30 - ..."
  const timeMatch = cleaned.match(/^(\d{1,2}:\d{2})\s+(.+)$/);
  if (!timeMatch) return null;

  const time = timeMatch[1].padStart(5, "0");
  const remainder = timeMatch[2].trim();

  // 按 " — " / " - " / "：" 分离地点标题与说明
  let title = remainder;
  let meta = "";

  const sepMatch = remainder.match(/^(.+?)\s*(?:—|–|\s-\s|：)\s*(.+)$/);
  if (sepMatch) {
    title = sepMatch[1].trim();
    meta = sepMatch[2].trim();
  } else {
    const paren = remainder.match(/^(.+?)[（(](.+)[）)]$/);
    if (paren) {
      title = paren[1].trim();
      meta = paren[2].trim();
    }
  }

  // 清理多余外层括号，让副文案更像杂志排版
  meta = meta.replace(/^[（(](.+)[）)]$/, "$1").trim();

  // 从已调用的高德 POI 结果中按名称匹配可用缩略图
  let matchedImage = inlineImg;
  if (!matchedImage) {
    for (const [poiName, url] of Object.entries(poiImages)) {
      if (title.includes(poiName) || poiName.includes(title)) {
        matchedImage = url;
        break;
      }
    }
  }

  const estimatedCost = parseCostNumber(meta);

  return {
    id: `stop-${index}-${time}`,
    time,
    title,
    meta,
    estimatedCost,
    imageUrl: matchedImage,
  };
}

function buildFallbackBlocks(rawContent: string): FallbackBlock[] {
  const blocks: FallbackBlock[] = [];
  for (const rawLine of rawContent.split(/\r?\n/)) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;
    if (/^#{1,6}\s+/.test(trimmed)) {
      blocks.push({ kind: "heading", text: stripInlineMarkdown(trimmed.replace(/^#{1,6}\s+/, "")) });
      continue;
    }
    if (/^[-*•]\s+/.test(trimmed)) {
      const body = stripInlineMarkdown(trimmed.replace(/^[-*•]\s+/, ""));
      const kv = body.match(/^([^：:]{2,16})[：:]\s*(.+)$/);
      if (kv) {
        blocks.push({ kind: "bullet", label: kv[1].trim(), text: kv[2].trim() });
      } else {
        blocks.push({ kind: "bullet", text: body });
      }
      continue;
    }
    blocks.push({ kind: "paragraph", text: stripInlineMarkdown(trimmed) });
  }
  return blocks;
}

/**
 * 将后端流式（或已暂停的半截）Markdown 输出解析为极简杂志风行程卡片结构，
 * 对非结构化回答提供优雅的 Markdown 兜底块。
 */
export function parseItineraryContent(
  rawContent: string,
  options?: { poiImages?: Record<string, string>; budgetTarget?: number },
): ParsedItinerary {
  const poiImages = options?.poiImages ?? {};
  const budgetTarget = options?.budgetTarget;

  const trimmed = rawContent.trim();
  if (!trimmed) {
    return {
      hasStructuredDays: false,
      overviewMeta: [],
      days: [],
      fallbackBlocks: [],
    };
  }

  const lines = trimmed.split(/\r?\n/);
  let overviewTitle: string | undefined;
  const overviewMeta: string[] = [];
  const days: DayCardData[] = [];
  let currentDay: DayCardData | null = null;
  let mode: "overview" | "day" | "budget" = "overview";

  const budgetRows: BudgetRow[] = [];
  let budgetTotal: number | undefined;
  let budgetRemaining: number | undefined;
  let budgetSummaryLine: string | undefined;

  for (let i = 0; i < lines.length; i += 1) {
    const rawLine = lines[i];
    const line = rawLine.trim();
    if (!line) continue;

    // 1. 识别分项预算标题
    if (isBudgetHeading(line)) {
      mode = "budget";
      currentDay = null;
      continue;
    }

    // 2. 识别 Day 标题
    const isHeadingLike = /^#{1,6}\s+/.test(line) || /^\*\*Day\s*\d+/i.test(line) || /^Day\s*\d+\s*[·•:：]/i.test(line);
    if (isHeadingLike) {
      const dayMatch = matchDayHeading(line);
      if (dayMatch) {
        mode = "day";
        const numStr = String(dayMatch.dayNum).padStart(2, "0");
        currentDay = {
          id: `day-${dayMatch.dayNum}-${days.length}`,
          dayNumber: numStr,
          eyebrow: `DAY ${numStr}`,
          themeTitle: dayMatch.themeTitle,
          subtitle: dayMatch.subtitle,
          stops: [],
          notes: [],
        };
        days.push(currentDay);
        continue;
      }
    }

    // 3. 顶部总览标题与元信息
    if (mode === "overview") {
      if (/^#{1,4}\s+/.test(line) && !overviewTitle) {
        overviewTitle = stripInlineMarkdown(line.replace(/^#{1,4}\s+/, ""));
        continue;
      }
      if (/^[-*•]\s+/.test(line)) {
        const cleanedMeta = stripInlineMarkdown(line.replace(/^[-*•]\s+/, ""));
        if (cleanedMeta) overviewMeta.push(cleanedMeta);
        continue;
      }
      const cleanedPlain = stripInlineMarkdown(line);
      if (cleanedPlain) overviewMeta.push(cleanedPlain);
      continue;
    }

    // 5. 分项预算区解析
    if (mode === "budget") {
      const cleaned = stripInlineMarkdown(line.replace(/^[-*•]\s+/, ""));
      const totalMatch = cleaned.match(/预估总花费[：:]\s*[¥￥]\s*([\d,]+)/);
      const remMatch = cleaned.match(/剩余(?:弹性)?预算[：:]\s*[¥￥]\s*([\d,]+)/);
      if (totalMatch || remMatch) {
        if (totalMatch) budgetTotal = Number.parseInt(totalMatch[1].replace(/,/g, ""), 10);
        if (remMatch) budgetRemaining = Number.parseInt(remMatch[1].replace(/,/g, ""), 10);
        budgetSummaryLine = cleaned;
        continue;
      }

      const rowMatch = cleaned.match(/^([^：:]+)[：:]\s*([¥￥]\s*[\d,]+)\s*(?:[（(](.+)[）)])?$/);
      if (rowMatch) {
        budgetRows.push({
          label: rowMatch[1].trim(),
          amount: rowMatch[2].replace(/\s+/g, ""),
          detail: (rowMatch[3] ?? "").trim(),
        });
      } else {
        budgetRows.push({ label: cleaned, amount: "", detail: "" });
      }
      continue;
    }

    // 6. Day / Continuation 卡片内时间轴解析
    if (currentDay) {
      const stop = parseTimelineStop(line, i, poiImages);
      if (stop) {
        currentDay.stops.push(stop);
      } else {
        const cleanedNote = stripInlineMarkdown(line.replace(/^[-*•]\s+/, ""));
        if (cleanedNote) {
          // 检测续写句中的总预算数字
          const contTotal = cleanedNote.match(/总预估花费(?:约)?\s*[¥￥]\s*([\d,]+)/);
          const contRem = cleanedNote.match(/剩余(?:弹性)?预算(?:约)?\s*[¥￥]\s*([\d,]+)/);
          if (contTotal) budgetTotal = Number.parseInt(contTotal[1].replace(/,/g, ""), 10);
          if (contRem) budgetRemaining = Number.parseInt(contRem[1].replace(/,/g, ""), 10);
          currentDay.notes.push(cleanedNote);
        }
      }
    }
  }

  // 计算单日及当前累计预估花费，便于暂停态展示预算余量
  let accumulatedStopCost = 0;
  for (const day of days) {
    let daySum = 0;
    for (const s of day.stops) {
      if (typeof s.estimatedCost === "number") {
        daySum += s.estimatedCost;
      }
    }
    if (daySum > 0) {
      day.estimatedDayCost = daySum;
      accumulatedStopCost += daySum;
    }
  }

  const estimatedTotalSoFar =
    budgetTotal ?? (accumulatedStopCost > 0 ? accumulatedStopCost : undefined);
  const remainingSoFar =
    budgetRemaining ??
    (typeof budgetTarget === "number" && typeof estimatedTotalSoFar === "number"
      ? Math.max(0, budgetTarget - estimatedTotalSoFar)
      : undefined);

  const hasStructuredDays = days.length > 0;
  const budget =
    budgetRows.length > 0 || budgetTotal !== undefined
      ? {
          rows: budgetRows,
          totalEstimated: budgetTotal,
          remainingBudget: budgetRemaining,
          summaryLine: budgetSummaryLine,
        }
      : undefined;

  return {
    hasStructuredDays,
    overviewTitle,
    overviewMeta,
    days,
    budget,
    estimatedTotalSoFar,
    remainingSoFar,
    fallbackBlocks: hasStructuredDays ? [] : buildFallbackBlocks(trimmed),
  };
}
