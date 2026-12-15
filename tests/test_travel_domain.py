from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from core.checkpoint import MemoryCheckpointStore
from core.context import AgentState, RuntimeContext
from core.engine import GraphEngine
from core.events import EventType
from core.llm import LLMClient
from core.prompts import PromptManager
from core.registry import ToolRegistry
from domain.graphs import build_travel_graph, get_mock_llm_handler
from domain.tools import (
    AMAP_READONLY_ROLES,
    build_amap_mcp_server_config,
    build_amap_mock_mcp_transport,
    is_amap_mock_mode,
    register_amap_tools,
)
from extensions.mcp import MCPBridgeManager
from extensions.memory import HeuristicMemoryExtractor, MemoryService, SQLiteMemoryStore


@pytest.mark.asyncio
async def test_amap_readonly_tools_allow_guest_and_hide_ctx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MOCK_MODE", "true")
    assert is_amap_mock_mode() is True

    reg = ToolRegistry()
    registered = register_amap_tools(reg)
    assert set(registered) == {
        "amap_maps_weather",
        "amap_maps_text_search",
        "amap_maps_around_search",
        "amap_maps_direction",
    }

    guest_ctx = RuntimeContext(user_id="local_guest", roles=("guest",))

    # 1. 第一重 RBAC：访客角色可完整看到全部 4 个高德只读工具，且 Schema 自动隐藏 ctx
    schemas = reg.get_openai_tools(guest_ctx)
    schema_names = {s["function"]["name"] for s in schemas}
    assert schema_names == set(registered)
    for schema in schemas:
        params = schema["function"]["parameters"]
        assert "ctx" not in params.get("properties", {})
        assert "ctx" not in params.get("required", [])

    # 2. 第二重 RBAC：guest 直接执行高德只读工具绝不触发 permission_denied，且返回稳定 Mock 数据
    weather_res = await reg.execute_tool("amap_maps_weather", {"city": "杭州"}, guest_ctx)
    assert weather_res.ok is True
    assert weather_res.permission_denied is False
    weather_payload = json.loads(weather_res.content)
    assert weather_payload["source"] == "amap_mock"
    assert weather_payload["city"] == "杭州"
    assert len(weather_payload["forecasts"]) == 3

    poi_res = await reg.execute_tool(
        "amap_maps_text_search",
        {"city": "杭州", "keywords": "美术馆 小吃", "indoor_only": True},
        guest_ctx,
    )
    assert poi_res.ok is True
    poi_payload = json.loads(poi_res.content)
    assert poi_payload["count"] >= 1
    assert all(p["indoor"] is True for p in poi_payload["pois"])

    around_res = await reg.execute_tool(
        "amap_maps_around_search",
        {"location": "120.1608,30.2449", "keywords": "咖啡馆", "city": "杭州"},
        guest_ctx,
    )
    assert around_res.ok is True
    assert json.loads(around_res.content)["count"] >= 1

    dir_res = await reg.execute_tool(
        "amap_maps_direction",
        {
            "origin": "中国美术学院美术馆",
            "destination": "河坊街老字号片儿川",
            "city": "杭州",
            "mode": "transit",
        },
        guest_ctx,
    )
    assert dir_res.ok is True
    assert json.loads(dir_res.content)["mode"] == "transit"


@pytest.mark.asyncio
async def test_amap_mcp_bridge_mock_allows_guest_role() -> None:
    cfg = build_amap_mcp_server_config(transport="memory")
    assert tuple(cfg.roles) == AMAP_READONLY_ROLES
    assert cfg.effective_prefix == "amap_"

    transport = build_amap_mock_mcp_transport()
    bridge = MCPBridgeManager()
    bridge.add_server(cfg, transport=transport)

    reg = ToolRegistry()
    names = await bridge.connect_and_register(reg)
    assert "amap_maps_weather" in names
    assert "amap_maps_text_search" in names

    guest_ctx = RuntimeContext(user_id="guest_traveler", roles=("guest",))
    res = await reg.execute_tool("amap_maps_weather", {"city": "成都"}, guest_ctx)
    assert res.ok is True
    assert res.permission_denied is False
    assert json.loads(res.content)["city"] == "成都"

    await bridge.disconnect_and_unregister(reg)


@pytest.mark.asyncio
async def test_end_to_end_travel_planning_weather_poi_route_itinerary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MOCK_MODE", "true")

    reg = ToolRegistry()
    register_amap_tools(reg)

    llm = LLMClient(mock_mode=True, mock_handler=get_mock_llm_handler())
    store = MemoryCheckpointStore()
    engine = GraphEngine(
        build_travel_graph(),
        llm=llm,
        registry=reg,
        prompts=PromptManager("domain/prompts"),
        checkpoint_store=store,
    )

    guest_ctx = RuntimeContext(user_id="local_guest", roles=("guest",), session_id="s_hz_trip")
    state = AgentState()
    events = [
        ev
        async for ev in engine.astream(
            state,
            guest_ctx,
            user_input="杭州3天2晚，预算2000，喜欢看展和地道小吃，节奏舒缓些。",
        )
    ]

    event_types = [ev.type for ev in events]
    assert EventType.NODE_START in event_types
    assert EventType.THINKING in event_types
    assert EventType.TOOL_CALL in event_types
    assert EventType.TOOL_RESULT in event_types
    assert EventType.TEXT_DELTA in event_types
    assert EventType.PERMISSION_DENIED not in event_types

    called_tools = [ev.data["tool_name"] for ev in events if ev.type == EventType.TOOL_CALL]
    assert called_tools == [
        "amap_maps_weather",
        "amap_maps_text_search",
        "amap_maps_direction",
    ]
    assert events[-1].type == EventType.RUN_END
    assert events[-1].data["status"] == "completed"

    assert "杭州" in state.final_answer
    assert "Day 1" in state.final_answer
    assert "分项预算估算" in state.final_answer
    assert "室内" in state.final_answer


@pytest.mark.asyncio
async def test_travel_memory_persists_long_term_preferences_and_recalls_across_sessions(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_MOCK_MODE", "true")
    reg = ToolRegistry()
    register_amap_tools(reg)

    mem_store = SQLiteMemoryStore(tmp_path / "travel_memories.db")
    mem_service = MemoryService(store=mem_store, extractor=HeuristicMemoryExtractor())

    llm = LLMClient(mock_mode=True, mock_handler=get_mock_llm_handler())
    engine = GraphEngine(
        build_travel_graph(),
        llm=llm,
        registry=reg,
        prompts=PromptManager("domain/prompts"),
        before_run_hooks=[mem_service.make_before_run_hook()],
        after_run_hooks=[mem_service.make_after_run_hook()],
    )

    traveler = RuntimeContext(user_id="traveler_lin", roles=("user",), tenant_id="default")

    # Turn 1：表达长期旅行偏好与忌口
    s1 = AgentState()
    await engine.arun(
        s1,
        traveler,
        user_input="周末两天成都逛吃，预算1500，喜欢看展和地道小吃，不吃辣，节奏舒缓些",
    )
    await mem_service.flush_pending_tasks(timeout=2.0)

    active_contents = [m.content for m in mem_store.list_active(tenant_id="default", user_id="traveler_lin")]
    assert any("不吃辣" in c for c in active_contents)
    assert any("看展" in c or "舒缓" in c for c in active_contents)

    # Turn 2：新会话自动召回长期偏好并融入行程输出
    s2 = AgentState()
    await engine.arun(
        s2,
        traveler.with_new_session(),
        user_input="杭州3天2晚，预算2000",
    )
    assert len(s2.data.get("recalled_memories", [])) >= 1
    assert "已融合长期偏好记忆" in s2.final_answer


@pytest.mark.asyncio
async def test_travel_pause_and_supplement_coffee_does_not_repeat_weather(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_MOCK_MODE", "true")
    reg = ToolRegistry()
    register_amap_tools(reg)

    store = MemoryCheckpointStore()
    llm = LLMClient(mock_mode=True, mock_handler=get_mock_llm_handler())
    engine = GraphEngine(
        build_travel_graph(),
        llm=llm,
        registry=reg,
        prompts=PromptManager("domain/prompts"),
        checkpoint_store=store,
    )

    ctx = RuntimeContext(user_id="local_guest", roles=("guest",), session_id="s_hz_coffee_pause")
    state = AgentState()
    cancel_event = asyncio.Event()

    # 初次生成：吐出第一段行程文字后触发用户主动暂停
    initial_tools: list[str] = []
    async for ev in engine.astream(
        state,
        ctx,
        user_input="杭州3天2晚，预算2000，喜欢看展和地道小吃，节奏舒缓些",
        cancel_event=cancel_event,
    ):
        if ev.type == EventType.TOOL_CALL:
            initial_tools.append(ev.data["tool_name"])
        if ev.type == EventType.TEXT_DELTA:
            cancel_event.set()

    assert initial_tools == ["amap_maps_weather", "amap_maps_text_search", "amap_maps_direction"]
    latest = await store.get_latest_checkpoint("s_hz_coffee_pause")
    assert latest is not None
    assert latest.status == "paused"

    # 暂停态输入补充要求“把下午换成室内咖啡馆”后续跑：绝不重复查天气，只按需增量查室内咖啡馆
    resumed_state = latest.state
    resumed_tools: list[str] = []
    resume_events = []
    async for ev in engine.aresume_paused(
        resumed_state,
        ctx,
        user_input="把下午换成室内咖啡馆",
    ):
        resume_events.append(ev)
        if ev.type == EventType.TOOL_CALL:
            resumed_tools.append(ev.data["tool_name"])

    assert "amap_maps_weather" not in resumed_tools
    assert resumed_tools == ["amap_maps_text_search"]
    assert resume_events[-1].data["status"] == "completed"
    assert "室内咖啡馆" in resumed_state.final_answer
