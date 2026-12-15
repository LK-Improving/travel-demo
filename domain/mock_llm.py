from __future__ import annotations

import json
import re
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from core.llm import LLMClient, LLMResponse, LLMStreamChunk, ToolCallRequest

_CITIES = (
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
)

_NON_SUBWAY_CITIES = frozenset({"大理", "丽江", "三亚", "桂林", "泉州"})
_DIRECT_RESUME_CUE = "请紧接上一条已暂停的未完成回复继续输出剩余内容"
_PREFIX_BLOCK_RE = re.compile(
    r"<<<PARTIAL_PREFIX_START>>>\n(.*?)\n<<<PARTIAL_PREFIX_END>>>",
    re.DOTALL,
)
_MEMORY_TAG_PREFIX_RE = re.compile(r"^\[[a-zA-Z0-9_:-]+\]\s*")


def _is_direct_resume_prompt(text: str) -> bool:
    return _DIRECT_RESUME_CUE in text


def _detect_city(texts: list[str], *, fallback_city: str = "") -> str:
    for text in reversed(texts):
        for city in _CITIES:
            if city in text:
                return city
    return fallback_city or "杭州"


def _detect_days(texts: list[str]) -> int:
    for text in reversed(texts):
        if m := re.search(r"(\d+)\s*天", text):
            return max(1, min(int(m.group(1)), 7))
        if any(kw in text for kw in ("周末两天", "两天", "2天")):
            return 2
        if any(kw in text for kw in ("三天", "3天")):
            return 3
        if any(kw in text for kw in ("四天", "4天")):
            return 4
    return 3


def _detect_budget(texts: list[str]) -> int:
    for text in reversed(texts):
        if m := re.search(r"(?:预算|人均|¥|￥)\s*(\d{3,5})", text):
            return int(m.group(1))
    return 2000


def _detect_keywords(user_text: str) -> str:
    kws: list[str] = []
    mapping = [
        ("咖啡", "室内咖啡馆"),
        ("展", "美术馆 博物馆"),
        ("博物馆", "博物馆 展馆"),
        ("小吃", "地道小吃"),
        ("美食", "地道小吃 老字号"),
        ("海景", "海景民宿 洱海"),
        ("自然", "自然慢游"),
        ("citywalk", "Citywalk 历史街区"),
    ]
    lower = user_text.lower()
    for probe, target in mapping:
        if probe in lower and target not in kws:
            kws.append(target)
    return " ".join(kws) if kws else "美术馆 地道小吃 室内咖啡馆"


def _safe_json_loads(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _extract_memory_lines(system_joined: str) -> list[str]:
    """提取系统提示词中召回的用户长期记忆，并去除 [preference] 等内部类别前缀。"""
    marker = "## 用户长期画像与偏好记忆"
    if marker not in system_joined:
        return []
    section = system_joined.split(marker, 1)[1]
    lines: list[str] = []
    for raw_line in section.splitlines()[1:]:
        stripped = raw_line.strip()
        if stripped.startswith("- "):
            cleaned = _MEMORY_TAG_PREFIX_RE.sub("", stripped[2:]).strip()
            if cleaned:
                lines.append(cleaned)
        elif stripped.startswith("##"):
            break
    return lines


def _extract_partial_prefix(messages: list[dict[str, Any]], latest_user: str) -> str:
    """提取暂停前已生成的半截助手文本（优先取内核显式标注的前缀，其次取上一条 assistant 消息）。"""
    if m := _PREFIX_BLOCK_RE.search(latest_user):
        return m.group(1)
    for msg in reversed(messages[:-1]):
        if msg.get("role") == "assistant" and not msg.get("tool_calls"):
            return str(msg.get("content", ""))
    return ""


def _slice_remaining_text(full_text: str, partial_prefix: str) -> str:
    """按已输出前缀做精准字符级切片，确保 partial_prefix + remaining 完整无缝衔接。"""
    if not partial_prefix:
        return full_text
    if full_text.startswith(partial_prefix):
        return full_text[len(partial_prefix) :]
    # 容错：若暂停期间长期记忆等上下文略有变化，使用截断尾段在完整文本中定位续写起点
    for window in (32, 16, 8, 4):
        if len(partial_prefix) >= window:
            tail = partial_prefix[-window:]
            idx = full_text.find(tail)
            if idx != -1:
                return full_text[idx + window :]
    return full_text[len(partial_prefix) :] if len(partial_prefix) < len(full_text) else ""


def _collect_tool_context(
    all_tool_msgs: list[dict[str, Any]],
    *,
    target_city: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """聚合目标城市的已完成高德天气、POI（合并多轮搜索并新结果优先）与路线数据。"""
    latest_weather: dict[str, Any] | None = None
    latest_route: dict[str, Any] | None = None
    poi_batches: list[dict[str, Any]] = []

    for tm in all_tool_msgs:
        tname = str(tm.get("name", ""))
        payload = _safe_json_loads(str(tm.get("content", "")))
        if not payload:
            continue
        payload_city = str(payload.get("city", "")).strip()
        city_matches = not payload_city or payload_city == target_city

        if "weather" in tname:
            if city_matches or latest_weather is None:
                latest_weather = payload
        elif "text_search" in tname or "around_search" in tname:
            if city_matches:
                poi_batches.append(payload)
        elif "direction" in tname and (city_matches or latest_route is None):
            latest_route = payload

    merged_poi_payload: dict[str, Any] | None = None
    if poi_batches:
        seen_keys: set[str] = set()
        merged_pois: list[dict[str, Any]] = []
        # 新一轮增量检索（如室内咖啡馆）排前，同时保留首轮查到的核心景点/美食/住宿
        for batch in reversed(poi_batches):
            for poi in batch.get("pois") or []:
                if not isinstance(poi, dict):
                    continue
                dedup_key = str(poi.get("id") or poi.get("name") or "")
                if dedup_key and dedup_key not in seen_keys:
                    seen_keys.add(dedup_key)
                    merged_pois.append(poi)
        merged_poi_payload = {
            **poi_batches[-1],
            "count": len(merged_pois),
            "pois": merged_pois,
        }

    return latest_weather, merged_poi_payload, latest_route


def _format_itinerary(
    *,
    city: str,
    days: int,
    budget: int,
    user_text: str,
    weather_data: dict[str, Any] | None,
    poi_data: dict[str, Any] | None,
    route_data: dict[str, Any] | None,
    memory_lines: list[str],
    supplement_note: str = "",
) -> str:
    forecasts = (weather_data or {}).get("forecasts") or []
    pois = (poi_data or {}).get("pois") or []
    weather_summary = (weather_data or {}).get("summary") or f"{city}未来 {days} 日天气温和"
    day1_rain = bool(forecasts and forecasts[0].get("rain_risk") == "high")
    has_subway = city not in _NON_SUBWAY_CITIES

    indoor_pois = [p for p in pois if p.get("indoor") and "住宿" not in str(p.get("category", ""))]
    food_pois = [
        p
        for p in pois
        if "小吃" in str(p.get("category", "")) or "美食" in str(p.get("tags", []))
    ]
    cafe_pois = [
        p
        for p in pois
        if "咖啡" in str(p.get("name", "")) or "咖啡" in str(p.get("category", ""))
    ]
    outdoor_pois = [p for p in pois if not p.get("indoor")]
    hotel_pois = [p for p in pois if "住宿" in str(p.get("category", ""))]

    non_hotel_pois = [p for p in pois if "住宿" not in str(p.get("category", ""))] or pois
    stop1_pool = indoor_pois if day1_rain and indoor_pois else (outdoor_pois or non_hotel_pois)
    stop1 = (
        stop1_pool[0]
        if stop1_pool
        else {
            "name": f"{city}核心艺术馆",
            "avg_cost": 0,
            "subway_station": "核心片区接驳可达",
            "highlights": "免费预约 · 空间开阔舒适",
        }
    )
    stop2 = (
        food_pois[0]
        if food_pois
        else (
            non_hotel_pois[1]
            if len(non_hotel_pois) > 1
            else {"name": f"{city}老字号地道小吃", "avg_cost": 40, "highlights": "地道本地风味"}
        )
    )
    wants_cafe = "咖啡" in supplement_note or "咖啡" in user_text
    if wants_cafe and cafe_pois:
        stop3 = cafe_pois[0]
    elif indoor_pois:
        alt_indoor = [p for p in indoor_pois if p.get("name") != stop1.get("name")]
        stop3 = alt_indoor[0] if alt_indoor else indoor_pois[0]
    elif cafe_pois:
        stop3 = cafe_pois[0]
    else:
        stop3 = stop1

    day2_candidates = [
        p
        for p in (outdoor_pois + non_hotel_pois)
        if p.get("name") not in {stop1.get("name"), stop2.get("name"), stop3.get("name")}
    ]
    day2_stop = (
        day2_candidates[0]
        if day2_candidates
        else (outdoor_pois[0] if outdoor_pois else non_hotel_pois[-1])
        if non_hotel_pois
        else {"name": f"{city}历史漫步街区", "avg_cost": 45, "highlights": "晴天慢游"}
    )
    hotel = (
        hotel_pois[0]
        if hotel_pois
        else {"name": f"{city}核心片区精品住宿", "avg_cost": 350}
    )

    nights = max(1, days - 1)
    hotel_cost = min(int(budget * 0.42), int(hotel.get("avg_cost", 350)) * nights)
    food_cost = int(min(budget * 0.28, days * 165))
    ticket_cost = int(min(budget * 0.10, days * 55))
    transit_cost = int(min(budget * 0.08, days * 35))
    total_est = hotel_cost + food_cost + ticket_cost + transit_cost
    remaining = max(0, budget - total_est)

    cluster_label = "按地铁沿线片区聚类" if has_subway else "按环线片区聚类"
    transit_hub_label = "地铁直达交通枢纽" if has_subway else "便捷接驳返程枢纽"
    hotel_note = "近地铁少折返" if has_subway else "近核心慢游片区少折返"

    lines: list[str] = [
        f"### 智游定制 · {city} {days}天{nights}晚个性化行程",
        f"- **高德实时天气**：{weather_summary}（{'Day 1 有雨，已自动启用室内避雨优先策略' if day1_rain else '天气适宜，室内外错峰搭配'}）",
        f"- **预算目标**：人均 ¥{budget:,}｜{cluster_label}，减少折返、节奏舒缓",
    ]
    if memory_lines:
        lines.append(f"- **已融合长期偏好记忆**：{'；'.join(memory_lines[:3])}")
    if supplement_note:
        lines.append(f"- **已按补充要求微调**：{supplement_note}")

    route_hint = (route_data or {}).get("route_summary") or "同片区接驳串联，单程约 15–22 分钟"
    day1_theme = "艺术看展与烟火气" if day1_rain else f"{city}初遇与慢节奏探索"
    day1_sub = "雨天室内优先" if day1_rain else (forecasts[0]["day_weather"] if forecasts else "舒缓启程")

    lines.extend(
        [
            "",
            f"#### Day 1 · {day1_theme}（{day1_sub}）",
            f"- **09:30** `{stop1['name']}` — {stop1.get('highlights', '精选地标')}（{stop1.get('subway_station', '便捷可达')}｜人均 ¥{stop1.get('avg_cost', 0)}）",
            f"- **12:00** `{stop2['name']}` — {stop2.get('highlights', '地道小吃')}（人均 ¥{stop2.get('avg_cost', 40)}｜交通：{route_hint}）",
            f"- **14:30** `{stop3['name']}` — {stop3.get('highlights', '室内舒缓小憩')}（建议 1.5~2 小时｜人均 ¥{stop3.get('avg_cost', 45)}）",
            f"- **18:30** 晚餐与夜游片区漫步 — 顺路回 `{hotel['name']}` 休息（零折返）",
        ]
    )

    if days >= 2:
        day2_weather = forecasts[1]["day_weather"] if len(forecasts) > 1 else "多云转晴"
        lines.extend(
            [
                "",
                f"#### Day 2 · {city}慢游与城市肌理（{day2_weather}）",
                f"- **09:30** `{day2_stop['name']}` — {day2_stop.get('highlights', '街区慢游')}（建议 2.5 小时｜人均 ¥{day2_stop.get('avg_cost', 45)}）",
                f"- **12:30** 周边{city}本地口碑小馆午餐 — 地道招牌菜，午后预留 1 小时茶歇",
                "- **15:00** 同片区独立书店或艺术手作空间体验 — 避开人流高峰",
            ]
        )

    if days >= 3:
        day3_weather = forecasts[2]["day_weather"] if len(forecasts) > 2 else "晴"
        lines.extend(
            [
                "",
                f"#### Day 3 · 自然清欢与从容返程（{day3_weather}）",
                f"- **09:30** {city}清晨轻徒步或湖畔/街区散步（不赶早、舒适收尾）",
                f"- **12:30** 返程前最后顿地道小吃 + 伴手礼采购，{transit_hub_label}",
            ]
        )

    lines.extend(
        [
            "",
            "#### 分项预算估算",
            f"- **住宿（{nights} 晚）**：¥{hotel_cost:,}（{hotel['name']}，{hotel_note}）",
            f"- **餐饮与小吃**：¥{food_cost:,}",
            f"- **门票与展馆/咖啡体验**：¥{ticket_cost:,}",
            f"- **高德预估市内交通**：¥{transit_cost:,}",
            f"- **预估总花费**：**¥{total_est:,}** ｜ **剩余弹性预算**：**¥{remaining:,}**（严格控制在 ¥{budget:,} 以内）",
        ]
    )
    return "\n".join(lines)


def _is_adjust_request(text: str) -> bool:
    return any(
        kw in text
        for kw in ("换成", "改成", "改为", "微调", "下午", "咖啡馆", "室内", "调整", "增加")
    )


def _is_weather_only_request(text: str) -> bool:
    return "天气" in text and not any(
        kw in text for kw in ("行程", "规划", "天", "攻略", "景点")
    )


def _is_travel_plan_request(text: str) -> bool:
    lower = text.lower()
    return any(
        kw in lower
        for kw in ("行程", "规划", "旅游", "旅行", "逛吃", "慢游", "天", "晚", "预算", "攻略", "玩")
    ) or any(c in text for c in _CITIES)


def _build_default_welcome(system_texts: list[str], available_tools: list[str]) -> str:
    first_prompt_line = system_texts[0].splitlines()[0] if system_texts and system_texts[0] else ""
    return (
        f"你好！我是「智游」个性化旅行规划助手。\n"
        f"- 当前系统提示词首行：{first_prompt_line}\n"
        f"- 当前可见工具：{available_tools or ['无']}\n"
        f"- 试试这样问：`杭州3天2晚，预算2000，喜欢看展和地道小吃，节奏舒缓些` 或 `大理3天2晚洱海慢游，预算2500，想住海景民宿`。"
    )


async def travel_mock_llm_handler(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
) -> AsyncGenerator[LLMStreamChunk, None]:
    """智游领域确定性流式 Mock LLM 处理器（支持查天气→查POI→查路线→行程规划、字符级精准续跑与熔断兜底）。"""
    system_texts = [str(m.get("content", "")) for m in messages if m.get("role") == "system"]
    system_joined = "\n".join(system_texts)
    memory_lines = _extract_memory_lines(system_joined)

    user_texts = [str(m.get("content", "")) for m in messages if m.get("role") == "user"]
    latest_user = user_texts[-1] if user_texts else ""
    is_direct_resume = _is_direct_resume_prompt(latest_user)
    real_user_texts = [u for u in user_texts if not _is_direct_resume_prompt(u)]
    active_real_user = real_user_texts[-1] if real_user_texts else ""

    all_tool_msgs = [m for m in messages if m.get("role") == "tool"]

    # 当前轮（最后一条真实 user 消息起）的工具返回
    last_real_user_idx = -1
    for i, msg in enumerate(messages):
        if msg.get("role") == "user" and not _is_direct_resume_prompt(str(msg.get("content", ""))):
            last_real_user_idx = i
    turn_messages = messages[last_real_user_idx:] if last_real_user_idx >= 0 else messages
    turn_tool_msgs = [m for m in turn_messages if m.get("role") == "tool"]

    available_tools = [
        t.get("function", {}).get("name", "")
        for t in (tools or [])
        if isinstance(t, dict)
    ]

    # 先从已执行天气工具中探测兜底城市，防止未在内置列表的城市误落回杭州
    tool_city_hint = ""
    for tm in reversed(all_tool_msgs):
        payload = _safe_json_loads(str(tm.get("content", "")))
        if isinstance(payload.get("city"), str) and payload["city"].strip():
            tool_city_hint = payload["city"].strip()
            break

    city = _detect_city(real_user_texts, fallback_city=tool_city_hint)
    days = _detect_days(real_user_texts)
    budget = _detect_budget(real_user_texts)
    latest_weather, latest_poi, latest_route = _collect_tool_context(
        all_tool_msgs,
        target_city=city,
    )

    # 1. max_steps 熔断兜底（显式 tools=None）
    if tools is None and any(
        kw in system_joined for kw in ("最大", "max_steps", "熔断", "禁止调用任何工具")
    ):
        fallback_reply = (
            f"[智游熔断兜底 | tools=None] 已触发最大步数保护，本次未再调用任何外部工具。\n"
            f"基于已获取的 {len(all_tool_msgs)} 条高德实时数据，建议为「{city}」优先保留室内备选与同片区美食，"
            f"并控制每日 3 处核心点位以保证舒缓体验。"
        )
        async for chunk in LLMClient.stream_text_chunks(fallback_reply):
            yield chunk
        return

    # 2. 暂停后直接续跑（无新补充文案）：重建当前会话完整目标文本并按 partial_text 精准字符级切片续吐
    if is_direct_resume:
        partial_prefix = _extract_partial_prefix(messages, latest_user)
        if _is_weather_only_request(active_real_user):
            w = latest_weather or {}
            full_text = (
                f"已通过高德天气获取 **{city}** 最新预报："
                f"{w.get('summary', '适宜出行')}。建议随身携带轻便雨具与薄外套。"
            )
        elif _is_adjust_request(active_real_user) and len(real_user_texts) >= 2:
            full_text = _format_itinerary(
                city=city,
                days=days,
                budget=budget,
                user_text=" ".join(real_user_texts),
                weather_data=latest_weather,
                poi_data=latest_poi,
                route_data=latest_route,
                memory_lines=memory_lines,
                supplement_note=active_real_user,
            )
        elif _is_travel_plan_request(" ".join(real_user_texts)):
            full_text = _format_itinerary(
                city=city,
                days=days,
                budget=budget,
                user_text=active_real_user,
                weather_data=latest_weather,
                poi_data=latest_poi,
                route_data=latest_route,
                memory_lines=memory_lines,
            )
        else:
            full_text = _build_default_welcome(system_texts, available_tools)

        remaining = _slice_remaining_text(full_text, partial_prefix)
        async for chunk in LLMClient.stream_text_chunks(remaining):
            yield chunk
        return

    lower_user = active_real_user.lower()

    # 3. 死循环熔断演练触发词
    if any(kw in lower_user for kw in ("死循环", "无限", "loop")):
        target_tool = (
            "amap_maps_weather"
            if "amap_maps_weather" in available_tools
            else (available_tools[0] if available_tools else "")
        )
        if target_tool:
            args = {"city": city} if target_tool == "amap_maps_weather" else {}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name=target_tool,
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return

    # 4. 暂停后带补充要求续跑 / 多轮微调（已有当前城市天气，绝不重查天气，按需仅增量查新类目 POI）
    has_city_weather = latest_weather is not None and latest_weather.get("city") == city
    if _is_adjust_request(active_real_user) and has_city_weather:
        turn_called = {str(m.get("name", "")) for m in turn_tool_msgs}
        if (
            "咖啡" in active_real_user
            and "amap_maps_text_search" in available_tools
            and "amap_maps_text_search" not in turn_called
        ):
            args = {"city": city, "keywords": "室内咖啡馆", "indoor_only": True}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_text_search",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return

        adjusted_reply = _format_itinerary(
            city=city,
            days=days,
            budget=budget,
            user_text=" ".join(real_user_texts),
            weather_data=latest_weather,
            poi_data=latest_poi,
            route_data=latest_route,
            memory_lines=memory_lines,
            supplement_note=active_real_user,
        )
        async for chunk in LLMClient.stream_text_chunks(adjusted_reply):
            yield chunk
        return

    # 5a. 纯天气查询
    if _is_weather_only_request(active_real_user):
        turn_called = {str(m.get("name", "")) for m in turn_tool_msgs}
        if "amap_maps_weather" in available_tools and "amap_maps_weather" not in turn_called:
            args = {"city": city}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_weather",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return
        w = latest_weather or {}
        reply = (
            f"已通过高德天气获取 **{city}** 最新预报："
            f"{w.get('summary', '适宜出行')}。建议随身携带轻便雨具与薄外套。"
        )
        async for chunk in LLMClient.stream_text_chunks(reply):
            yield chunk
        return

    # 5b. 完整多步规划（查天气 → 查景点 POI → 查路线 → 输出结构化行程与预算）
    if _is_travel_plan_request(active_real_user):
        turn_called = {str(m.get("name", "")) for m in turn_tool_msgs}

        # Step 1: 查高德实时天气
        if "amap_maps_weather" in available_tools and "amap_maps_weather" not in turn_called:
            args = {"city": city}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_weather",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return

        # Step 2: 查高德景点/美食 POI
        if "amap_maps_text_search" in available_tools and "amap_maps_text_search" not in turn_called:
            keywords = _detect_keywords(active_real_user)
            args = {"city": city, "keywords": keywords, "indoor_only": False}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_text_search",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return

        # Step 3: 查高德接驳路线（减少折返）
        if "amap_maps_direction" in available_tools and "amap_maps_direction" not in turn_called:
            pois = (latest_poi or {}).get("pois") or []
            non_hotel = [p for p in pois if "住宿" not in str(p.get("category", ""))] or pois
            indoor_pois = [p for p in non_hotel if p.get("indoor")]
            food_pois = [
                p
                for p in non_hotel
                if "小吃" in str(p.get("category", "")) or "美食" in str(p.get("tags", []))
            ]
            origin = str((indoor_pois or non_hotel)[0]["name"]) if non_hotel else f"{city}核心景点"
            dest = (
                str(food_pois[0]["name"])
                if food_pois
                else (str(non_hotel[1]["name"]) if len(non_hotel) > 1 else f"{city}老字号小吃")
            )
            args = {"origin": origin, "destination": dest, "city": city, "mode": "transit"}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_direction",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(
                    content="",
                    tool_calls=[tc],
                    finish_reason="tool_calls",
                    model="mock-travel-llm",
                ),
            )
            return

        # Step 4: 汇总所有高德数据生成每日时间轴与分项预算
        final_itinerary = _format_itinerary(
            city=city,
            days=days,
            budget=budget,
            user_text=active_real_user,
            weather_data=latest_weather,
            poi_data=latest_poi,
            route_data=latest_route,
            memory_lines=memory_lines,
        )
        async for chunk in LLMClient.stream_text_chunks(final_itinerary):
            yield chunk
        return

    # 6. 默认欢迎/闲聊回复
    reply = _build_default_welcome(system_texts, available_tools)
    async for chunk in LLMClient.stream_text_chunks(reply):
        yield chunk
