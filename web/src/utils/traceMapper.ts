import type { TraceStep } from "../types/agent";

const KNOWN_CITIES = [
  "杭州",
  "成都",
  "大理",
  "北京",
  "上海",
  "西安",
  "苏州",
  "南京",
  "厦门",
  "青岛",
  "重庆",
  "广州",
  "深圳",
  "长沙",
  "武汉",
  "昆明",
  "丽江",
  "三亚",
  "桂林",
  "洛阳",
  "泉州",
];

export function extractCityFromText(text: string): string | null {
  for (const city of KNOWN_CITIES) {
    if (text.includes(city)) return city;
  }
  const match = text.match(/^([\u4e00-\u9fff]{2,4})(?:\s*[·•,，\s]|\d+天)/);
  return match ? match[1] : null;
}

export function extractBudgetFromText(text: string): number | undefined {
  const direct = text.match(/(?:预算|人均|¥|￥)\s*(\d{3,5})/);
  if (direct) {
    const val = Number.parseInt(direct[1], 10);
    return Number.isFinite(val) ? val : undefined;
  }
  return undefined;
}

export function isAmapToolName(toolName: string): boolean {
  const lower = toolName.toLowerCase();
  return lower.includes("amap") || lower.startsWith("maps_") || lower.includes("_maps_");
}

export function describeToolCallStart(
  toolName: string,
  args: Record<string, unknown>,
): string {
  const city = typeof args.city === "string" ? args.city : "";
  const keywords = typeof args.keywords === "string" ? args.keywords : "";
  const origin = typeof args.origin === "string" ? args.origin : "";
  const destination = typeof args.destination === "string" ? args.destination : "";
  const skillName = typeof args.skill_name === "string" ? args.skill_name : "";

  if (toolName.includes("weather")) {
    return `正在查询${city || "目的地"}高德未来 3 日天气...`;
  }
  if (toolName.includes("text_search")) {
    return `正在检索${city ? `${city} ` : ""}「${keywords || "精选景点"}」高分点位...`;
  }
  if (toolName.includes("around_search")) {
    return `正在检索周边「${keywords || "避雨与特色去处"}」...`;
  }
  if (toolName.includes("direction")) {
    if (origin && destination) {
      return `正在规划 ${origin} 至 ${destination} 接驳路线...`;
    }
    return `正在规划${city || "市内"}地铁与步行接驳路线...`;
  }
  if (toolName === "load_skill") {
    return `正在载入规划规范（${skillName || "SOP"}）...`;
  }
  if (toolName === "recall_user_memory") {
    return "正在读取你的长期出行偏好记忆...";
  }
  return `正在调用 ${toolName}...`;
}

function safeParseJson(raw: unknown): Record<string, unknown> | null {
  if (typeof raw !== "string") return null;
  try {
    const parsed = JSON.parse(raw) as unknown;
    return parsed && typeof parsed === "object" ? (parsed as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export function describeToolResult(
  toolName: string,
  rawResult: unknown,
  ok: boolean,
): { title: string; preview: string; poiImages: Record<string, string> } {
  const poiImages: Record<string, string> = {};
  const parsed = safeParseJson(rawResult);

  if (!ok) {
    return {
      title: `${toolName} 查询未能完成，已自动尝试降级处理`,
      preview: typeof rawResult === "string" ? rawResult.slice(0, 220) : "调用失败",
      poiImages,
    };
  }

  if (parsed) {
    if (toolName.includes("weather")) {
      const summary = typeof parsed.summary === "string" ? parsed.summary : "";
      const city = typeof parsed.city === "string" ? parsed.city : "";
      const title = summary
        ? `已获取${summary}`
        : `已获取${city || "目的地"}高德未来 3 日天气`;
      return {
        title,
        preview: summary || JSON.stringify(parsed).slice(0, 260),
        poiImages,
      };
    }

    if (toolName.includes("text_search") || toolName.includes("around_search")) {
      const pois = Array.isArray(parsed.pois) ? (parsed.pois as Record<string, unknown>[]) : [];
      const names: string[] = [];
      for (const poi of pois) {
        const name = typeof poi.name === "string" ? poi.name : "";
        if (name) names.push(name);
        const imgUrl = extractPoiImageUrl(poi);
        if (name && imgUrl) {
          poiImages[name] = imgUrl;
        }
      }
      const count = typeof parsed.count === "number" ? parsed.count : pois.length;
      const indoorOnly = parsed.indoor_only === true;
      const title = indoorOnly
        ? `已筛选 ${count} 处室内避雨精选点位，按片区聚类`
        : `已筛选 ${count} 处高分展馆与地道去处，按地铁沿线聚类`;
      return {
        title,
        preview: names.length > 0 ? names.slice(0, 5).join(" · ") : `共返回 ${count} 条 POI`,
        poiImages,
      };
    }

    if (toolName.includes("direction")) {
      const duration = parsed.duration_minutes;
      const cost = parsed.estimated_cost;
      const summary = typeof parsed.route_summary === "string" ? parsed.route_summary : "";
      const title =
        typeof duration === "number"
          ? `已核实地铁/步行接驳：约 ${duration} 分钟${typeof cost === "number" && cost > 0 ? `，票价 ¥${cost}` : ""}`
          : "已完成片区接驳路线规划，减少折返";
      return {
        title,
        preview: summary || title,
        poiImages,
      };
    }

    if (toolName === "load_skill") {
      const name = typeof parsed.name === "string" ? parsed.name : "travel_planning_sop";
      return {
        title: `已加载旅行规划指南（${name}）`,
        preview: typeof parsed.description === "string" ? parsed.description : name,
        poiImages,
      };
    }

    if (toolName === "recall_user_memory") {
      const count = typeof parsed.count === "number" ? parsed.count : 0;
      return {
        title: `已匹配 ${count} 条长期旅行偏好记忆`,
        preview: `召回条数：${count}`,
        poiImages,
      };
    }
  }

  return {
    title: `已完成 ${toolName} 实时查询`,
    preview: typeof rawResult === "string" ? rawResult.slice(0, 200) : "查询成功",
    poiImages,
  };
}

function extractPoiImageUrl(poi: Record<string, unknown>): string | null {
  const directCandidates = [poi.image_url, poi.imageUrl, poi.photo, poi.cover];
  for (const cand of directCandidates) {
    if (typeof cand === "string" && /^https?:\/\//i.test(cand.trim())) {
      return cand.trim();
    }
  }
  if (Array.isArray(poi.photos) && poi.photos.length > 0) {
    const first = poi.photos[0];
    if (typeof first === "string" && /^https?:\/\//i.test(first.trim())) {
      return first.trim();
    }
    if (first && typeof first === "object") {
      const url = (first as Record<string, unknown>).url;
      if (typeof url === "string" && /^https?:\/\//i.test(url.trim())) {
        return url.trim();
      }
    }
  }
  return null;
}

export function cleanThinkingText(raw: string): string {
  return raw
    .replace(/（意图=[a-z_]+，/g, "（")
    .replace(/\s+/g, " ")
    .trim();
}

export function describeNodeStatus(nodeName: string | null): string {
  if (!nodeName) return "正在规划您的行程...";
  if (nodeName.includes("router")) {
    return "正在梳理城市、天数、预算与偏好...";
  }
  if (nodeName.includes("executor")) {
    return "正在结合高德实时数据编排路线...";
  }
  return "正在规划您的行程...";
}

export function inferStreamingPillStatus(rawContent: string, activeStep?: TraceStep): string {
  if (rawContent.includes("分项预算")) {
    return "正在为您核算分项预算与剩余余量...";
  }
  const dayMatches = [...rawContent.matchAll(/Day\s*(\d+)/gi)];
  if (dayMatches.length > 0) {
    const latestDay = dayMatches[dayMatches.length - 1][1];
    return `正在为您生成 Day ${latestDay} 行程...`;
  }
  if (activeStep) {
    return activeStep.title;
  }
  return "正在为您编排个性化行程...";
}
