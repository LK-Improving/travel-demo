from __future__ import annotations

import json
import re
from collections.abc import AsyncGenerator
from typing import Any

# 确保高德只读旅行工具完成装饰器注册
import domain.tools.amap_tools  # noqa: F401
from core.context import AgentState, RuntimeContext
from core.engine import END, CompiledGraph, EngineRuntime, StateGraph
from core.events import AgentEvent, EventType

_KNOWN_CITIES: tuple[str, ...] = (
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

_PREF_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("看展", "艺术看展"),
    ("美术馆", "艺术看展"),
    ("博物馆", "艺术看展"),
    ("小吃", "地道小吃"),
    ("美食", "地道小吃"),
    ("咖啡", "室内咖啡馆"),
    ("慢游", "自然慢游"),
    ("自然", "自然慢游"),
    ("citywalk", "Citywalk"),
    ("亲子", "亲子休闲"),
    ("海景", "海景民宿"),
    ("室内", "室内优先"),
)

_CONSTRAINT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("舒缓", "节奏舒缓"),
    ("轻松", "节奏舒缓"),
    ("不赶", "节奏舒缓"),
    ("不吃辣", "不吃辣"),
    ("不吃太辣", "不吃太辣"),
    ("微辣", "微辣优先"),
    ("避雨", "雨天室内优先"),
)


def extract_travel_profile(
    messages: list[dict[str, Any]],
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """从多轮用户消息中增量提取五维旅行画像（目的地、天数、预算、喜好、节奏/忌口）。"""
    profile: dict[str, Any] = {
        "destination": (existing or {}).get("destination", ""),
        "days": (existing or {}).get("days"),
        "days_label": (existing or {}).get("days_label", ""),
        "budget": (existing or {}).get("budget"),
        "budget_label": (existing or {}).get("budget_label", ""),
        "preferences": list((existing or {}).get("preferences", [])),
        "constraints": list((existing or {}).get("constraints", [])),
    }

    user_texts = [str(m.get("content", "")) for m in messages if m.get("role") == "user"]
    for text in user_texts:
        lower = text.lower()
        for city in _KNOWN_CITIES:
            if city in text:
                profile["destination"] = city
                break

        if m := re.search(r"(\d+)\s*天(?:\s*(\d+)\s*晚)?", text):
            d = int(m.group(1))
            n = int(m.group(2)) if m.group(2) else max(1, d - 1)
            profile["days"] = d
            profile["days_label"] = f"{d}天{n}晚"
        elif "两天" in text:
            profile["days"] = 2
            profile["days_label"] = "2天1晚"
        elif "三天" in text:
            profile["days"] = 3
            profile["days_label"] = "3天2晚"

        if m := re.search(r"(?:预算|人均|¥|￥)\s*(\d{3,5})", text):
            amount = int(m.group(1))
            profile["budget"] = amount
            profile["budget_label"] = f"¥{amount:,}"

        for probe, label in _PREF_KEYWORDS:
            if probe in lower and label not in profile["preferences"]:
                profile["preferences"].append(label)

        for probe, label in _CONSTRAINT_KEYWORDS:
            if probe in lower and label not in profile["constraints"]:
                profile["constraints"].append(label)

    return profile


def _classify_travel_intent(last_user_msg: str, profile: dict[str, Any]) -> str:
    lower = last_user_msg.lower()
    if any(kw in lower for kw in ("死循环", "无限", "loop")):
        return "loop_stress_test"
    if any(kw in lower for kw in ("换成", "改成", "改为", "微调", "调整")):
        return "itinerary_adjust"
    if "路线" in lower or "怎么走" in lower or "地铁" in lower and "行程" not in lower:
        return "route_query"
    if "天气" in lower and not any(kw in lower for kw in ("行程", "规划", "天", "攻略", "景点")):
        return "weather_query"
    if any(kw in lower for kw in ("行程", "规划", "旅游", "旅行", "逛吃", "慢游", "攻略", "预算")) or profile.get("destination"):
        return "itinerary_planning"
    return "general_chat"


def _summarize_completed_tools(state: AgentState) -> tuple[int, list[str], str]:
    """统计本会话已完成的高德工具调用与天气摘要，供前端渲染『AI 思考与高德查询轨迹』。"""
    tool_msgs = [m for m in state.messages if m.get("role") == "tool"]
    amap_tools = [str(m.get("name", "")) for m in tool_msgs if "amap" in str(m.get("name", ""))]
    weather_summary = ""
    for m in reversed(tool_msgs):
        if "weather" in str(m.get("name", "")):
            try:
                data = json.loads(str(m.get("content", "")))
                if isinstance(data, dict) and data.get("summary"):
                    weather_summary = str(data["summary"])
                    break
            except json.JSONDecodeError:
                pass
    return len(amap_tools), amap_tools, weather_summary


async def travel_planner_router_node(
    state: AgentState,
    ctx: RuntimeContext,
    runtime: EngineRuntime,
) -> AsyncGenerator[AgentEvent, None]:
    """节点 1：五维旅行画像解析与意图分流节点（零额外 LLM 成本，发射结构化 THINKING 轨迹）。"""
    last_user_msg = ""
    for msg in reversed(state.messages):
        if msg.get("role") == "user":
            last_user_msg = str(msg.get("content", ""))
            break

    profile = extract_travel_profile(state.messages, existing=state.data.get("travel_profile"))
    intent = _classify_travel_intent(last_user_msg, profile)

    state.data["travel_profile"] = profile
    state.data["intent"] = intent

    visible_tools = [
        t["function"]["name"] for t in runtime.registry.get_openai_tools(ctx)
    ]
    state.data["visible_tools"] = visible_tools
    recalled_memories = state.data.get("recalled_memories") or []

    dest_txt = profile.get("destination") or "待确认城市"
    days_txt = profile.get("days_label") or "弹性天数"
    budget_txt = profile.get("budget_label") or "弹性预算"
    prefs_txt = "、".join(profile.get("preferences") or []) or "通用精选"

    yield AgentEvent(
        type=EventType.THINKING,
        data={
            "stage": "profile_analysis",
            "intent": intent,
            "travel_profile": profile,
            "memory_recalled_count": len(recalled_memories),
            "content": (
                f"已解析旅行需求：{dest_txt} · {days_txt} · 预算 {budget_txt} · "
                f"偏好[{prefs_txt}]（意图={intent}，已召回长期记忆 {len(recalled_memories)} 条）"
            ),
        },
        trace_id=ctx.trace_id,
        session_id=ctx.session_id,
        node="travel_planner_router",
    )


async def travel_agent_executor_node(
    state: AgentState,
    ctx: RuntimeContext,
    runtime: EngineRuntime,
) -> AsyncGenerator[AgentEvent, None]:
    """节点 2：主旅行规划推理与高德工具调度节点（实时渲染 YAML+Jinja2 Prompt，支持 /reload 热重载）。"""
    # 续跑或补充新需求时刷新五维画像，确保新增偏好即时生效
    profile = extract_travel_profile(state.messages, existing=state.data.get("travel_profile"))
    state.data["travel_profile"] = profile

    amap_count, amap_tools, weather_summary = _summarize_completed_tools(state)
    dest = profile.get("destination") or "目的地"
    budget_label = profile.get("budget_label") or "目标预算"

    if state.data.get("resume_mode") == "paused_direct":
        thinking_stage = "resume_direct"
        thinking_text = (
            f"正在从暂停断点无缝续跑，直接复用已完成的高德查询（{amap_count} 项）继续生成行程..."
        )
    elif state.data.get("resume_mode") == "paused_with_supplement":
        thinking_stage = "resume_supplement"
        thinking_text = (
            f"已吸收补充要求，复用既有 {amap_count} 项高德数据并按需增量检索后调整方案..."
        )
    elif amap_count == 0:
        thinking_stage = "weather_lookup"
        thinking_text = f"正在规划{dest}行程，准备调用高德实时天气与景点数据..."
    elif amap_count == 1:
        thinking_stage = "poi_discovery"
        prefix = f"已获取{weather_summary}，" if weather_summary else "已完成首项高德查询，"
        thinking_text = f"{prefix}正在按天气与个人喜好筛选高分展馆与地道小吃..."
    elif amap_count == 2:
        thinking_stage = "route_clustering"
        thinking_text = f"已汇总{dest}高分 POI，正在调用高德路线规划按地铁沿线聚类减少折返..."
    else:
        thinking_stage = "itinerary_synthesis"
        thinking_text = (
            f"已完成 {amap_count} 项高德实时查询，正在结合雨天室内偏好与 {budget_label} 预算编排每日时间轴..."
        )

    yield AgentEvent(
        type=EventType.THINKING,
        data={
            "stage": thinking_stage,
            "amap_calls_completed": amap_count,
            "amap_tools_used": amap_tools,
            "content": thinking_text,
        },
        trace_id=ctx.trace_id,
        session_id=ctx.session_id,
        node="travel_agent_executor",
    )

    doc = runtime.prompts.get("assistant")
    visible_tools = [
        t["function"]["name"] for t in runtime.registry.get_openai_tools(ctx)
    ]
    system_prompt = runtime.prompts.render(
        "assistant",
        "system",
        prompt_version=doc.version,
        user_id=ctx.user_id,
        roles=list(ctx.roles),
        intent=state.data.get("intent", "itinerary_planning"),
        travel_profile=profile,
        available_tools=visible_tools,
        skills_catalog_prompt=state.data.get("skills_catalog_prompt", ""),
        memory_context_prompt=state.data.get("memory_context_prompt", ""),
    )

    async for event in runtime.run_llm_step(
        state,
        ctx,
        system_prompt=system_prompt,
        node_name="travel_agent_executor",
    ):
        yield event


def _should_continue(state: AgentState, _ctx: RuntimeContext) -> str:
    """条件边：存在待继续的工具结果时回环至 travel_agent_executor，否则结束。"""
    return "continue" if state.data.get("needs_continue") else "done"


def build_travel_graph() -> CompiledGraph:
    """构建智游双节点图：travel_planner_router -> travel_agent_executor (多步工具回环) -> END。"""
    graph = StateGraph(name="zhiyou_travel_planner")
    graph.add_node("travel_planner_router", travel_planner_router_node)
    graph.add_node("travel_agent_executor", travel_agent_executor_node)
    graph.set_entry_point("travel_planner_router")
    graph.add_edge("travel_planner_router", "travel_agent_executor")
    graph.add_conditional_edges(
        "travel_agent_executor",
        _should_continue,
        path_map={
            "continue": "travel_agent_executor",
            "done": END,
        },
    )
    return graph.compile()
