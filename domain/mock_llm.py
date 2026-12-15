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


def _detect_city(texts: list[str]) -> str:
    for text in reversed(texts):
        for city in _CITIES:
            if city in text:
                return city
    return "杭州"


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
    marker = "## 用户长期画像与偏好记忆"
    if marker not in system_joined:
        return []
    section = system_joined.split(marker, 1)[1]
    lines: list[str] = []
    for raw_line in section.splitlines()[1:]:
        stripped = raw_line.strip()
        if stripped.startswith("- "):
            lines.append(stripped[2:])
        elif stripped.startswith("##"):
            break
    return lines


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

    indoor_pois = [p for p in pois if p.get("indoor")]
    food_pois = [p for p in pois if "小吃" in str(p.get("category", "")) or "美食" in str(p.get("tags", []))]
    cafe_pois = [p for p in pois if "咖啡" in str(p.get("name", "")) or "咖啡" in str(p.get("category", ""))]
    outdoor_pois = [p for p in pois if not p.get("indoor")]
    hotel_pois = [p for p in pois if "住宿" in str(p.get("category", ""))]

    stop1 = (indoor_pois or pois)[0] if (indoor_pois or pois) else {"name": f"{city}美术馆", "avg_cost": 0, "subway_station": "地铁1号线", "highlights": "免费预约 · 室内避雨"}
    stop2 = food_pois[0] if food_pois else (pois[1] if len(pois) > 1 else {"name": f"{city}老字号小吃", "avg_cost": 40, "highlights": "地道本地风味"})
    stop3 = (
        cafe_pois[0]
        if ("咖啡" in supplement_note or "咖啡" in user_text) and cafe_pois
        else (indoor_pois[1] if len(indoor_pois) > 1 else (cafe_pois[0] if cafe_pois else stop1))
    )
    day2_stop = outdoor_pois[0] if outdoor_pois else (pois[-1] if pois else {"name": f"{city}滨水历史街区", "avg_cost": 45, "highlights": "晴天慢游"})
    hotel = hotel_pois[0] if hotel_pois else {"name": f"{city}地铁沿线精品酒店", "avg_cost": 350}

    nights = max(1, days - 1)
    hotel_cost = min(int(budget * 0.42), int(hotel.get("avg_cost", 350)) * nights)
    food_cost = int(min(budget * 0.28, days * 165))
    ticket_cost = int(min(budget * 0.10, days * 55))
    transit_cost = int(min(budget * 0.08, days * 35))
    total_est = hotel_cost + food_cost + ticket_cost + transit_cost
    remaining = max(0, budget - total_est)

    lines: list[str] = [
        f"### 智游定制 · {city} {days}天{nights}晚个性化行程",
        f"- **高德实时天气**：{weather_summary}（{'Day 1 有雨，已自动启用室内避雨优先策略' if day1_rain else '天气适宜，室内外错峰搭配'}）",
        f"- **预算目标**：人均 ¥{budget:,}｜按地铁沿线片区聚类，减少折返、节奏舒缓",
    ]
    if memory_lines:
        lines.append(f"- **已融合长期偏好记忆**：{'；'.join(memory_lines[:3])}")
    if supplement_note:
        lines.append(f"- **已按补充要求微调**：{supplement_note}")

    route_hint = (route_data or {}).get("route_summary") or "地铁/步行串联同片区点位，单程约 15–22 分钟"

    lines.extend(
        [
            "",
            f"#### Day 1 · 艺术看展与烟火气（{'雨天室内优先' if day1_rain else '舒缓启程'}）",
            f"- **09:30** `{stop1['name']}` — {stop1.get('highlights', '室内展馆')}（{stop1.get('subway_station', '地铁直达')}｜人均 ¥{stop1.get('avg_cost', 0)}）",
            f"- **12:00** `{stop2['name']}` — {stop2.get('highlights', '地道小吃')}（人均 ¥{stop2.get('avg_cost', 40)}｜交通：{route_hint}）",
            f"- **14:30** `{stop3['name']}` — {stop3.get('highlights', '室内避雨小憩')}（建议 1.5~2 小时｜人均 ¥{stop3.get('avg_cost', 45)}）",
            f"- **18:30** 晚餐与夜游片区漫步 — 顺路回 `{hotel['name']}` 休息（零折返）",
        ]
    )

    if days >= 2:
        lines.extend(
            [
                "",
                f"#### Day 2 · 放晴慢游与城市肌理（{forecasts[1]['day_weather'] if len(forecasts) > 1 else '多云转晴'}）",
                f"- **09:30** `{day2_stop['name']}` — {day2_stop.get('highlights', '街区慢游')}（建议 2.5 小时｜人均 ¥{day2_stop.get('avg_cost', 45)}）",
                "- **12:30** 周边本地老馆午餐 — 清淡/地道招牌菜，午后预留 1 小时茶歇",
                "- **15:00** 同片区独立书店或非遗手作馆体验 — 避开人流高峰",
            ]
        )

    if days >= 3:
        lines.extend(
            [
                "",
                f"#### Day 3 · 自然清欢与从容返程（{forecasts[2]['day_weather'] if len(forecasts) > 2 else '晴'}）",
                "- **09:30** 公园/茶山轻徒步或湖畔散步（不赶早、舒适收尾）",
                "- **12:30** 返程前最后顿地道小吃 + 伴手礼采购，地铁直达交通枢纽",
            ]
        )

    lines.extend(
        [
            "",
            "#### 分项预算估算",
            f"- **住宿（{nights} 晚）**：¥{hotel_cost:,}（{hotel['name']}，近地铁少折返）",
            f"- **餐饮与小吃**：¥{food_cost:,}",
            f"- **门票与展馆/咖啡体验**：¥{ticket_cost:,}",
            f"- **高德预估市内交通**：¥{transit_cost:,}",
            f"- **预估总花费**：**¥{total_est:,}** ｜ **剩余弹性预算**：**¥{remaining:,}**（严格控制在 ¥{budget:,} 以内）",
        ]
    )
    return "\n".join(lines)


async def travel_mock_llm_handler(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
) -> AsyncGenerator[LLMStreamChunk, None]:
    """智游领域确定性流式 Mock LLM 处理器（支持查天气→查POI→查路线→行程规划、暂停续跑与熔断兜底）。"""
    system_texts = [str(m.get("content", "")) for m in messages if m.get("role") == "system"]
    system_joined = "\n".join(system_texts)
    memory_lines = _extract_memory_lines(system_joined)

    user_texts = [str(m.get("content", "")) for m in messages if m.get("role") == "user"]
    latest_user = user_texts[-1] if user_texts else ""

    # 当前会话历史中已经完成的所有工具返回（用于暂停续跑时避免重复调用已完成的高德工具）
    all_tool_msgs = [m for m in messages if m.get("role") == "tool"]

    # 当前轮（最后一条 user 消息起）的工具返回
    last_user_idx = -1
    for i, msg in enumerate(messages):
        if msg.get("role") == "user":
            last_user_idx = i
    turn_messages = messages[last_user_idx:] if last_user_idx >= 0 else messages
    turn_tool_msgs = [m for m in turn_messages if m.get("role") == "tool"]

    available_tools = [
        t.get("function", {}).get("name", "")
        for t in (tools or [])
        if isinstance(t, dict)
    ]

    # 1. max_steps 熔断兜底（显式 tools=None）
    if tools is None and any(
        kw in system_joined for kw in ("最大", "max_steps", "熔断", "禁止调用任何工具")
    ):
        city = _detect_city(user_texts)
        fallback_reply = (
            f"[智游熔断兜底 | tools=None] 已触发最大步数保护，本次未再调用任何外部工具。\n"
            f"基于已获取的 {len(all_tool_msgs)} 条高德实时数据，建议为「{city}」优先保留雨天室内展馆与地铁同线美食，"
            f"并控制每日 3 处核心点位以保证舒缓体验。"
        )
        async for chunk in LLMClient.stream_text_chunks(fallback_reply):
            yield chunk
        return

    # 2. 暂停后直接续跑（无新用户文案，引擎附加了接续提示）：绝不重复调用已完成的高德工具
    if "请紧接上一条已暂停的未完成回复继续输出剩余内容" in latest_user:
        city = _detect_city(user_texts[:-1])
        days = _detect_days(user_texts[:-1])
        budget = _detect_budget(user_texts[:-1])
        continuation = (
            f"\n\n#### 续写剩余行程与预算汇总（{city} · 无缝接续）\n"
            f"- **Day 1 下午（室内避雨）**：南宋御街独立咖啡馆小憩 1.5 小时（人均 ¥48），步行 8 分钟串联河坊街夜游。\n"
            f"- **Day {days} 收尾与预算核对**：总预估花费约 ¥{int(budget * 0.82):,}，剩余弹性预算 ¥{int(budget * 0.18):,}，"
            f"已完整复用暂停前的高德天气与 POI 查询结果。"
        )
        async for chunk in LLMClient.stream_text_chunks(continuation):
            yield chunk
        return

    lower_user = latest_user.lower()

    # 3. 死循环熔断演练触发词
    if any(kw in lower_user for kw in ("死循环", "无限", "loop")):
        target_tool = "amap_maps_weather" if "amap_maps_weather" in available_tools else (available_tools[0] if available_tools else "")
        if target_tool:
            args = {"city": "杭州"} if target_tool == "amap_maps_weather" else {}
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

    city = _detect_city(user_texts)
    days = _detect_days(user_texts)
    budget = _detect_budget(user_texts)

    # 提取历史上最近一次已完成的天气、POI、路线数据
    latest_weather: dict[str, Any] | None = None
    latest_poi: dict[str, Any] | None = None
    latest_route: dict[str, Any] | None = None
    for tm in all_tool_msgs:
        tname = str(tm.get("name", ""))
        payload = _safe_json_loads(str(tm.get("content", "")))
        if not payload:
            continue
        if "weather" in tname:
            latest_weather = payload
        elif "text_search" in tname or "around_search" in tname:
            latest_poi = payload
        elif "direction" in tname:
            latest_route = payload

    # 4. 暂停后带补充要求续跑 / 多轮微调（已有该城市天气，不重查天气，按需仅增量查新类目 POI）
    is_adjust_request = any(
        kw in latest_user for kw in ("换成", "改成", "改为", "微调", "下午", "咖啡馆", "室内", "调整", "增加")
    )
    has_city_weather = latest_weather is not None and latest_weather.get("city") == city
    if is_adjust_request and has_city_weather:
        turn_called = {str(m.get("name", "")) for m in turn_tool_msgs}
        if (
            "咖啡" in latest_user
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
            user_text=" ".join(user_texts),
            weather_data=latest_weather,
            poi_data=latest_poi,
            route_data=latest_route,
            memory_lines=memory_lines,
            supplement_note=latest_user,
        )
        async for chunk in LLMClient.stream_text_chunks(adjusted_reply):
            yield chunk
        return

    # 5. 完整旅行规划多步编排：查天气 -> 查景点 POI -> 查地铁/步行路线 -> 规划行程
    is_travel_plan = any(
        kw in lower_user
        for kw in ("行程", "规划", "旅游", "旅行", "逛吃", "慢游", "天", "晚", "预算", "攻略", "玩")
    ) or any(c in latest_user for c in _CITIES)

    # 5a. 纯天气查询
    if "天气" in latest_user and not any(kw in latest_user for kw in ("行程", "规划", "天", "攻略", "景点")):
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
                response=LLMResponse(content="", tool_calls=[tc], finish_reason="tool_calls", model="mock-travel-llm"),
            )
            return
        w = latest_weather or {}
        reply = f"已通过高德天气获取 **{city}** 最新预报：{w.get('summary', '适宜出行')}。建议随身携带轻便雨具与薄外套。"
        async for chunk in LLMClient.stream_text_chunks(reply):
            yield chunk
        return

    # 5b. 完整多步规划（查天气 → 查景点 POI → 查路线 → 输出结构化行程与预算）
    if is_travel_plan:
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
                response=LLMResponse(content="", tool_calls=[tc], finish_reason="tool_calls", model="mock-travel-llm"),
            )
            return

        # Step 2: 查高德景点/美食 POI（根据天气决定室内优先级）
        if "amap_maps_text_search" in available_tools and "amap_maps_text_search" not in turn_called:
            keywords = _detect_keywords(latest_user)
            args = {"city": city, "keywords": keywords, "indoor_only": False}
            tc = ToolCallRequest(
                id=f"mock_call_{uuid.uuid4().hex[:8]}",
                name="amap_maps_text_search",
                arguments_raw=json.dumps(args, ensure_ascii=False),
                arguments=args,
            )
            yield LLMStreamChunk(
                type="done",
                response=LLMResponse(content="", tool_calls=[tc], finish_reason="tool_calls", model="mock-travel-llm"),
            )
            return

        # Step 3: 查高德地铁/步行接驳路线（减少折返）
        if "amap_maps_direction" in available_tools and "amap_maps_direction" not in turn_called:
            pois = (latest_poi or {}).get("pois") or []
            indoor_pois = [p for p in pois if p.get("indoor")]
            food_pois = [
                p
                for p in pois
                if "小吃" in str(p.get("category", "")) or "美食" in str(p.get("tags", []))
            ]
            origin = str((indoor_pois or pois)[0]["name"]) if pois else f"{city}美术馆"
            dest = (
                str(food_pois[0]["name"])
                if food_pois
                else (str(pois[1]["name"]) if len(pois) > 1 else f"{city}老字号小吃")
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
                response=LLMResponse(content="", tool_calls=[tc], finish_reason="tool_calls", model="mock-travel-llm"),
            )
            return

        # Step 4: 汇总所有高德数据生成每日时间轴与分项预算
        final_itinerary = _format_itinerary(
            city=city,
            days=days,
            budget=budget,
            user_text=latest_user,
            weather_data=latest_weather,
            poi_data=latest_poi,
            route_data=latest_route,
            memory_lines=memory_lines,
        )
        async for chunk in LLMClient.stream_text_chunks(final_itinerary):
            yield chunk
        return

    # 6. 默认欢迎/闲聊回复（展示提示词首行方便验证 /reload）
    first_prompt_line = system_texts[0].splitlines()[0] if system_texts and system_texts[0] else ""
    reply = (
        f"你好！我是「智游」个性化旅行规划助手。\n"
        f"- 当前系统提示词首行：{first_prompt_line}\n"
        f"- 当前可见工具：{available_tools or ['无']}\n"
        f"- 试试这样问：`杭州3天2晚，预算2000，喜欢看展和地道小吃，节奏舒缓些` 或 `周末两天成都逛吃，预算1500，不吃太辣`。"
    )
    async for chunk in LLMClient.stream_text_chunks(reply):
        yield chunk
