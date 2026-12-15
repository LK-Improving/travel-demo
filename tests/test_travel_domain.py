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
from extensions.memory import (
    HeuristicMemoryExtractor,
    InMemoryMemoryStore,
    MemoryCandidate,
    MemoryService,
    SQLiteMemoryStore,
)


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


@pytest.mark.asyncio
async def test_dali_pause_mid_text_and_direct_resume_matches_full_output_without_crosstalk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MOCK_MODE", "true")

    reg = ToolRegistry()
    register_amap_tools(reg)

    mem_store = InMemoryMemoryStore()
    mem_store.upsert_memory(
        tenant_id="default",
        user_id="traveler_dali",
        candidate=MemoryCandidate(
            content="用户偏好舒缓节奏",
            category="preference",
            memory_key="pref:pace",
        ),
    )
    mem_service = MemoryService(store=mem_store, extractor=HeuristicMemoryExtractor())

    prompt_text = "大理3天2晚洱海慢游，预算2500，想住海景民宿"
    llm = LLMClient(mock_mode=True, mock_handler=get_mock_llm_handler())
    store = MemoryCheckpointStore()
    engine = GraphEngine(
        build_travel_graph(),
        llm=llm,
        registry=reg,
        prompts=PromptManager("domain/prompts"),
        checkpoint_store=store,
        before_run_hooks=[mem_service.make_before_run_hook()],
    )

    # 1. 基线：未暂停的完整大理行程输出
    baseline_ctx = RuntimeContext(
        user_id="traveler_dali",
        roles=("guest",),
        session_id="s_dali_baseline",
    )
    baseline_state = AgentState()
    await engine.arun(baseline_state, baseline_ctx, user_input=prompt_text)
    expected_full = baseline_state.final_answer

    # 校验两处细节打磨：去除 [preference] 标签前缀、无重复“晴转晴转多云”天气描述、无杭州串台
    assert "[preference]" not in expected_full
    assert "用户偏好舒缓节奏" in expected_full
    assert "晴转晴转多云" not in expected_full
    assert "晴间多云" in expected_full
    assert "南宋御街" not in expected_full
    assert "河坊街" not in expected_full
    assert "杭州" not in expected_full

    # 2. 中途在“用户偏好舒”附近触发暂停
    paused_ctx = RuntimeContext(
        user_id="traveler_dali",
        roles=("guest",),
        session_id="s_dali_pause_direct",
    )
    paused_state = AgentState()
    cancel_event = asyncio.Event()
    streamed_before_pause = ""

    async for ev in engine.astream(
        paused_state,
        paused_ctx,
        user_input=prompt_text,
        cancel_event=cancel_event,
    ):
        if ev.type == EventType.TEXT_DELTA:
            streamed_before_pause += str(ev.data.get("delta", ""))
            if "用户偏好" in streamed_before_pause:
                cancel_event.set()

    latest = await store.get_latest_checkpoint("s_dali_pause_direct")
    assert latest is not None
    assert latest.status == "paused"
    assert latest.state.paused_state is not None
    partial_prefix = latest.state.paused_state.partial_text
    assert 0 < len(partial_prefix) < len(expected_full)
    assert "Day 1" not in partial_prefix

    # 3. 直接续跑（无新文案）：按字符精准续吐剩余文本，合并结果与基线逐字一致
    resumed_state = latest.state
    resumed_deltas: list[str] = []
    resumed_tools: list[str] = []
    resume_events = []
    async for ev in engine.aresume_paused(resumed_state, paused_ctx, user_input=None):
        resume_events.append(ev)
        if ev.type == EventType.TOOL_CALL:
            resumed_tools.append(str(ev.data.get("tool_name")))
        elif ev.type == EventType.TEXT_DELTA:
            resumed_deltas.append(str(ev.data.get("delta", "")))

    assert resumed_tools == []
    resumed_suffix = "".join(resumed_deltas)
    assert partial_prefix + resumed_suffix == expected_full
    assert resumed_state.final_answer == expected_full
    assert resume_events[-1].type == EventType.RUN_END
    assert resume_events[-1].data["status"] == "completed"
    assert resume_events[-1].data["final_answer"] == expected_full
    assert "#### Day 1" in expected_full
    assert "#### Day 2" in expected_full
    assert "#### Day 3" in expected_full
    assert "#### 分项预算估算" in expected_full
    for forbidden in ("南宋御街", "河坊街", "杭州", "续写剩余行程"):
        assert forbidden not in resumed_state.final_answer


@pytest.mark.asyncio
async def test_dali_pause_and_supplement_stays_in_dali_without_crosstalk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)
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

    ctx = RuntimeContext(user_id="guest_dali", roles=("guest",), session_id="s_dali_supplement")
    state = AgentState()
    cancel_event = asyncio.Event()

    async for ev in engine.astream(
        state,
        ctx,
        user_input="大理3天2晚洱海慢游，预算2500，想住海景民宿",
        cancel_event=cancel_event,
    ):
        if ev.type == EventType.TEXT_DELTA:
            cancel_event.set()

    latest = await store.get_latest_checkpoint("s_dali_supplement")
    assert latest is not None
    assert latest.status == "paused"

    resumed_state = latest.state
    resumed_calls: list[tuple[str, dict]] = []
    async for ev in engine.aresume_paused(
        resumed_state,
        ctx,
        user_input="把下午换成室内咖啡馆",
    ):
        if ev.type == EventType.TOOL_CALL:
            resumed_calls.append((str(ev.data["tool_name"]), dict(ev.data["arguments"])))

    # 仅增量查询大理室内咖啡馆，绝不重查天气且绝不串台杭州
    assert [name for name, _ in resumed_calls] == ["amap_maps_text_search"]
    assert resumed_calls[0][1]["city"] == "大理"
    assert "大理" in resumed_state.final_answer
    assert "大理床单厂艺术区与独立室内咖啡馆" in resumed_state.final_answer
    assert "洱海" in resumed_state.final_answer
    for forbidden in ("杭州", "南宋御街", "河坊街", "西湖"):
        assert forbidden not in resumed_state.final_answer
