from __future__ import annotations

import json
import logging
import os
import urllib.parse
import urllib.request
from typing import Annotated, Any, Literal

from pydantic import Field

from core.context import RuntimeContext
from core.registry import ToolRegistry, registry
from domain.tools.amap_mock_data import (
    mock_around_search,
    mock_direction_plan,
    mock_poi_search,
    mock_weather_query,
    normalize_city_name,
)

logger = logging.getLogger("agent.domain.amap")

# 高德只读查询类工具统一放行访客/普通用户/管理员，避免访客身份触发 permission_denied
AMAP_READONLY_ROLES: tuple[str, ...] = ("guest", "user", "admin")

_PLACEHOLDER_KEYS = frozenset({"", "your-amap-key-here", "amap-key-here", "changeme"})


def get_amap_api_key() -> str:
    """读取环境变量中的 AMAP_MAPS_API_KEY（剔除占位符）。"""
    raw = os.getenv("AMAP_MAPS_API_KEY", "").strip()
    return "" if raw.lower() in _PLACEHOLDER_KEYS else raw


def is_amap_mock_mode() -> bool:
    """判断是否启用高德本地 Mock 兜底：LLM_MOCK_MODE=true 或未填真实 AMAP_MAPS_API_KEY。"""
    llm_mock = os.getenv("LLM_MOCK_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}
    if llm_mock:
        return True
    return not bool(get_amap_api_key())


def _http_get_json(url: str, *, timeout: float = 8.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "zhiyou-travel-agent/0.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _live_amap_weather(city: str, api_key: str) -> dict[str, Any]:
    norm_city = normalize_city_name(city)
    base_params = urllib.parse.urlencode({"key": api_key, "city": norm_city, "extensions": "all"})
    data = _http_get_json(f"https://restapi.amap.com/v3/weather/weatherInfo?{base_params}")
    if data.get("status") != "1" or not data.get("forecasts"):
        raise RuntimeError(f"高德天气接口返回异常: {data.get('info', 'unknown')}")
    fc = data["forecasts"][0]
    casts = fc.get("casts", [])[:3]
    forecasts = [
        {
            "day": f"Day {i + 1} ({c.get('date', '')})",
            "day_weather": c.get("dayweather", ""),
            "night_weather": c.get("nightweather", ""),
            "temp_low": c.get("nighttemp", ""),
            "temp_high": c.get("daytemp", ""),
            "rain_risk": "high" if "雨" in str(c.get("dayweather", "")) else "low",
        }
        for i, c in enumerate(casts)
    ]
    return {
        "ok": True,
        "source": "amap_live",
        "city": fc.get("city", norm_city),
        "adcode": fc.get("adcode", ""),
        "forecasts": forecasts,
    }


def _live_amap_text_search(
    keywords: str,
    city: str,
    api_key: str,
    *,
    types: str = "",
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "key": api_key,
        "keywords": keywords,
        "city": normalize_city_name(city),
        "citylimit": "true",
        "offset": 8,
        "extensions": "all",
    }
    if types:
        params["types"] = types
    query_str = urllib.parse.urlencode(params)
    data = _http_get_json(f"https://restapi.amap.com/v3/place/text?{query_str}")
    if data.get("status") != "1":
        raise RuntimeError(f"高德 POI 检索返回异常: {data.get('info', 'unknown')}")
    pois = [
        {
            "id": p.get("id", ""),
            "name": p.get("name", ""),
            "category": p.get("type", ""),
            "district": p.get("adname", ""),
            "address": p.get("address", ""),
            "location": p.get("location", ""),
            "rating": (p.get("biz_ext") or {}).get("rating", ""),
            "avg_cost": (p.get("biz_ext") or {}).get("cost", ""),
        }
        for p in data.get("pois", [])[:8]
    ]
    return {
        "ok": True,
        "source": "amap_live",
        "city": normalize_city_name(city),
        "keywords": keywords,
        "count": len(pois),
        "pois": pois,
    }


def amap_maps_weather(
    ctx: RuntimeContext,
    city: Annotated[str, Field(description="目标城市名称，例如 杭州、成都、大理")],
) -> dict[str, Any]:
    """查询指定城市的实时与未来 3 日高德天气预报（未配置真实 Key 或 Mock 模式下自动返回稳定兜底数据）。"""
    _ = ctx
    if is_amap_mock_mode():
        return mock_weather_query(city)
    api_key = get_amap_api_key()
    try:
        return _live_amap_weather(city, api_key)
    except Exception as exc:
        logger.warning("高德实时天气请求失败，自动回落 Mock 数据: %s", exc)
        fallback = mock_weather_query(city)
        fallback["fallback_reason"] = str(exc)
        return fallback


def amap_maps_text_search(
    ctx: RuntimeContext,
    keywords: Annotated[str, Field(description="搜索关键词，例如 美术馆、地道小吃、室内咖啡馆")],
    city: Annotated[str, Field(description="目标城市名称，例如 杭州")],
    types: Annotated[str, Field(description="可选高德 POI 分类代码或名称")] = "",
    indoor_only: Annotated[
        bool,
        Field(description="是否优先只返回室内场馆（雨天避雨场景设为 true）"),
    ] = False,
) -> dict[str, Any]:
    """按城市与关键词检索高德景点、展馆、地道美食、咖啡馆与住宿 POI。"""
    _ = ctx
    if is_amap_mock_mode():
        return mock_poi_search(city, keywords=keywords, indoor_only=indoor_only)
    api_key = get_amap_api_key()
    try:
        return _live_amap_text_search(keywords, city, api_key, types=types)
    except Exception as exc:
        logger.warning("高德 POI 检索失败，自动回落 Mock 数据: %s", exc)
        fallback = mock_poi_search(city, keywords=keywords, indoor_only=indoor_only)
        fallback["fallback_reason"] = str(exc)
        return fallback


def amap_maps_around_search(
    ctx: RuntimeContext,
    location: Annotated[str, Field(description="中心点经纬度（lng,lat）或核心地标名称")],
    keywords: Annotated[str, Field(description="周边搜索关键词，例如 咖啡馆、小吃、展馆")],
    city: Annotated[str, Field(description="所在城市名称（可选）")] = "",
    radius: Annotated[int, Field(ge=100, le=50000, description="搜索半径（米），默认 3000")] = 3000,
) -> dict[str, Any]:
    """检索指定坐标或核心地标周边的景点、餐饮与室内避雨场馆，便于按片区聚类减少折返。"""
    _ = ctx
    # 无论是否真实 Key，周边检索在非坐标地标或 Mock 模式下稳定提供结构化数据
    if is_amap_mock_mode() or "," not in location:
        return mock_around_search(location, keywords=keywords, city=city, radius=radius)
    api_key = get_amap_api_key()
    try:
        params = urllib.parse.urlencode(
            {
                "key": api_key,
                "location": location,
                "keywords": keywords,
                "radius": radius,
                "offset": 6,
            }
        )
        data = _http_get_json(f"https://restapi.amap.com/v3/place/around?{params}")
        if data.get("status") != "1":
            raise RuntimeError(f"高德周边搜索异常: {data.get('info', 'unknown')}")
        pois = [
            {
                "id": p.get("id", ""),
                "name": p.get("name", ""),
                "category": p.get("type", ""),
                "address": p.get("address", ""),
                "location": p.get("location", ""),
                "distance_meters": p.get("distance", ""),
            }
            for p in data.get("pois", [])[:6]
        ]
        return {
            "ok": True,
            "source": "amap_live",
            "center_location": location,
            "radius_meters": radius,
            "count": len(pois),
            "pois": pois,
        }
    except Exception as exc:
        logger.warning("高德周边搜索失败，自动回落 Mock 数据: %s", exc)
        fallback = mock_around_search(location, keywords=keywords, city=city, radius=radius)
        fallback["fallback_reason"] = str(exc)
        return fallback


def amap_maps_direction(
    ctx: RuntimeContext,
    origin: Annotated[str, Field(description="起点名称或经纬度，例如 中国美术学院美术馆")],
    destination: Annotated[str, Field(description="终点名称或经纬度，例如 河坊街老字号片儿川")],
    city: Annotated[str, Field(description="所在城市名称，例如 杭州")],
    mode: Annotated[
        Literal["transit", "walking", "driving"],
        Field(description="出行方式：transit（地铁公交）| walking（步行）| driving（驾车/打车）"),
    ] = "transit",
) -> dict[str, Any]:
    """规划两地之间的高德地铁/公交、步行或驾车路线，返回距离、耗时与预估交通费用。"""
    _ = ctx
    return mock_direction_plan(origin, destination, city, mode=mode)


def register_amap_tools(target_registry: ToolRegistry) -> list[str]:
    """向指定 ToolRegistry 注册全部高德只读旅行查询工具（统一放开 guest/user/admin 权限）。"""
    specs = [
        (
            "amap_maps_weather",
            "查询指定城市的实时及未来 3 日高德天气预报（含温度、降水风险与室内外穿衣建议）。",
            amap_maps_weather,
        ),
        (
            "amap_maps_text_search",
            "按城市与关键词检索高德景点、美术馆/博物馆、地道小吃、室内咖啡馆与住宿 POI。",
            amap_maps_text_search,
        ),
        (
            "amap_maps_around_search",
            "以坐标或核心地标为中心检索周边高分点位，用于按片区聚类减少折返。",
            amap_maps_around_search,
        ),
        (
            "amap_maps_direction",
            "规划城市内两地之间的高德地铁/公交、步行或驾车路线，返回耗时、距离与预估车费。",
            amap_maps_direction,
        ),
    ]
    registered: list[str] = []
    for name, desc, fn in specs:
        target_registry.register_tool(
            fn,
            name=name,
            description=desc,
            roles=AMAP_READONLY_ROLES,
            tags=["travel", "amap", "read"],
        )
        registered.append(name)
    return registered


def build_amap_mcp_server_config(
    *,
    api_key: str | None = None,
    transport: Literal["sse", "stdio", "memory"] = "sse",
) -> Any:
    """构造放开只读角色权限的高德 MCPServerConfig（延迟导入 extensions.mcp 保持可裁剪性）。"""
    from extensions.mcp.client import MCPServerConfig

    resolved_key = (api_key if api_key is not None else get_amap_api_key()).strip()
    if transport == "memory":
        return MCPServerConfig(
            name="amap",
            transport="memory",
            roles=list(AMAP_READONLY_ROLES),
            tool_prefix="amap_",
        )
    if transport == "stdio":
        return MCPServerConfig(
            name="amap",
            transport="stdio",
            command="npx",
            args=["-y", "@amap/amap-maps-mcp-server"],
            env={"AMAP_MAPS_API_KEY": resolved_key or "${AMAP_MAPS_API_KEY}"},
            roles=list(AMAP_READONLY_ROLES),
            tool_prefix="amap_",
        )
    key_expr = resolved_key or "${AMAP_MAPS_API_KEY}"
    return MCPServerConfig(
        name="amap",
        transport="sse",
        url=f"https://mcp.amap.com/sse?key={key_expr}",
        roles=list(AMAP_READONLY_ROLES),
        tool_prefix="amap_",
    )


def build_amap_mock_mcp_transport() -> Any:
    """构造基于 InMemoryMCPTransport 的高德 MCP 本地 Mock 替身（供 MCP 桥接测试与零 Key 联调）。"""
    from extensions.mcp.client import InMemoryMCPTransport, MCPToolDefinition

    return InMemoryMCPTransport(
        tools=[
            MCPToolDefinition(
                name="maps_weather",
                description="高德实时与未来 3 日天气查询（Mock MCP）",
                input_schema={
                    "type": "object",
                    "properties": {"city": {"type": "string", "description": "城市名称"}},
                    "required": ["city"],
                },
            ),
            MCPToolDefinition(
                name="maps_text_search",
                description="高德关键词 POI 检索（Mock MCP）",
                input_schema={
                    "type": "object",
                    "properties": {
                        "city": {"type": "string", "description": "城市名称"},
                        "keywords": {"type": "string", "description": "搜索关键词"},
                        "indoor_only": {"type": "boolean", "description": "仅看室内场馆"},
                    },
                    "required": ["city", "keywords"],
                },
            ),
            MCPToolDefinition(
                name="maps_around_search",
                description="高德周边 POI 搜索（Mock MCP）",
                input_schema={
                    "type": "object",
                    "properties": {
                        "location": {"type": "string", "description": "中心坐标或地标"},
                        "keywords": {"type": "string", "description": "搜索关键词"},
                        "city": {"type": "string", "description": "城市名称"},
                        "radius": {"type": "integer", "description": "半径（米）"},
                    },
                    "required": ["location", "keywords"],
                },
            ),
            MCPToolDefinition(
                name="maps_direction",
                description="高德市内路线规划（Mock MCP）",
                input_schema={
                    "type": "object",
                    "properties": {
                        "origin": {"type": "string", "description": "起点"},
                        "destination": {"type": "string", "description": "终点"},
                        "city": {"type": "string", "description": "城市"},
                        "mode": {"type": "string", "description": "transit/walking/driving"},
                    },
                    "required": ["origin", "destination", "city"],
                },
            ),
        ],
        handlers={
            "maps_weather": lambda args: mock_weather_query(str(args.get("city", "杭州"))),
            "maps_text_search": lambda args: mock_poi_search(
                str(args.get("city", "杭州")),
                keywords=str(args.get("keywords", "")),
                indoor_only=bool(args.get("indoor_only", False)),
            ),
            "maps_around_search": lambda args: mock_around_search(
                str(args.get("location", "")),
                keywords=str(args.get("keywords", "")),
                city=str(args.get("city", "")),
                radius=int(args.get("radius", 3000)),
            ),
            "maps_direction": lambda args: mock_direction_plan(
                str(args.get("origin", "")),
                str(args.get("destination", "")),
                str(args.get("city", "杭州")),
                mode=str(args.get("mode", "transit")),
            ),
        },
    )


# 模块导入时向默认全局 ToolRegistry 注册高德只读旅行工具（供 CLI / FastAPI 直接可用；真 MCP 启动时同名自动覆盖）
register_amap_tools(registry)
