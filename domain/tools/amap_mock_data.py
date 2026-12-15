from __future__ import annotations

from typing import Any

# 热门城市高德 Mock 实时天气、POI 与路线数据集（用于 LLM_MOCK_MODE=true 或未配置真实 AMAP_MAPS_API_KEY）
_CITY_DATASETS: dict[str, dict[str, Any]] = {
    "杭州": {
        "adcode": "330100",
        "city": "杭州",
        "live": {
            "weather": "小雨",
            "temperature": "18",
            "wind_direction": "东北",
            "wind_power": "3级",
            "humidity": "82%",
        },
        "forecasts": [
            {
                "day": "Day 1",
                "day_weather": "小雨",
                "night_weather": "阴",
                "temp_low": 16,
                "temp_high": 21,
                "rain_risk": "high",
                "tip": "白天有小雨，建议优先安排室内美术馆、博物馆与老字号堂食。",
            },
            {
                "day": "Day 2",
                "day_weather": "多云转晴",
                "night_weather": "晴",
                "temp_low": 17,
                "temp_high": 23,
                "rain_risk": "low",
                "tip": "天气转晴、体感舒适，适合运河漫步与西湖沿线慢游。",
            },
            {
                "day": "Day 3",
                "day_weather": "晴",
                "night_weather": "多云",
                "temp_low": 18,
                "temp_high": 24,
                "rain_risk": "low",
                "tip": "阳光温和，适合茶山轻徒步或街区 Citywalk 后从容返程。",
            },
        ],
        "pois": [
            {
                "id": "HZ_POI_01",
                "name": "中国美术学院美术馆",
                "category": "展馆",
                "tags": ["看展", "艺术", "美术馆", "室内", "景点"],
                "indoor": True,
                "district": "上城区·南山路片区",
                "subway_station": "地铁1号线定安路站",
                "location": "120.1608,30.2449",
                "rating": 4.9,
                "avg_cost": 0,
                "duration_hours": 2.0,
                "open_hours": "09:00-17:00（周一闭馆，免费预约）",
                "highlights": "免费预约 · 建筑空间克制雅致 · 室内避雨首选",
            },
            {
                "id": "HZ_POI_02",
                "name": "河坊街老字号片儿川（奎元馆/菊英面馆片区）",
                "category": "地道小吃",
                "tags": ["小吃", "美食", "老字号", "不辣", "午餐", "室内"],
                "indoor": True,
                "district": "上城区·吴山河坊街片区",
                "subway_station": "地铁7号线吴山广场站",
                "location": "120.1695,30.2408",
                "rating": 4.7,
                "avg_cost": 35,
                "duration_hours": 1.0,
                "open_hours": "08:00-21:00",
                "highlights": "鲜笋雪菜片儿川、葱包桧、定胜糕 · 清淡鲜香不辣",
            },
            {
                "id": "HZ_POI_03",
                "name": "杭州工艺美术博物馆（运河桥西馆群）",
                "category": "展馆",
                "tags": ["看展", "博物馆", "非遗", "艺术", "室内", "景点"],
                "indoor": True,
                "district": "拱墅区·运河桥西片区",
                "subway_station": "地铁5号线大运河站",
                "location": "120.1389,30.3198",
                "rating": 4.8,
                "avg_cost": 0,
                "duration_hours": 2.0,
                "open_hours": "09:00-16:30（免费免预约）",
                "highlights": "油纸伞与扇艺展陈 · 毗邻小河直街 · 室内安静好逛",
            },
            {
                "id": "HZ_POI_04",
                "name": "南宋御街·凤凰寺旁独立室内咖啡馆（铁手/山丘风）",
                "category": "咖啡馆",
                "tags": ["咖啡", "咖啡馆", "室内", "下午茶", "舒缓", "避雨"],
                "indoor": True,
                "district": "上城区·南宋御街片区",
                "subway_station": "地铁1号线定安路站",
                "location": "120.1712,30.2435",
                "rating": 4.8,
                "avg_cost": 48,
                "duration_hours": 1.5,
                "open_hours": "09:30-21:00",
                "highlights": "安静临窗雨景座 · 手冲精品与桂花拿铁 · 步行8分钟达河坊街",
            },
            {
                "id": "HZ_POI_05",
                "name": "小河直街历史文化街区与地道杭帮小馆",
                "category": "街区与小吃",
                "tags": ["citywalk", "小吃", "美食", "慢游", "运河", "景点"],
                "indoor": False,
                "district": "拱墅区·小河直街片区",
                "subway_station": "地铁5号线大运河站",
                "location": "120.1415,30.3122",
                "rating": 4.7,
                "avg_cost": 65,
                "duration_hours": 2.0,
                "open_hours": "全天开放",
                "highlights": "青石板水乡慢行 · 葱油拌面与桂花酒酿圆子 · 节奏舒缓",
            },
            {
                "id": "HZ_POI_06",
                "name": "浙江省博物馆（孤山馆区）与北山街漫步",
                "category": "展馆与自然",
                "tags": ["看展", "博物馆", "西湖", "自然", "慢游", "室内", "景点"],
                "indoor": True,
                "district": "西湖区·孤山北山街片区",
                "subway_station": "地铁1号线凤起路站换乘西湖内环线",
                "location": "120.1445,30.2530",
                "rating": 4.8,
                "avg_cost": 0,
                "duration_hours": 2.5,
                "open_hours": "09:00-17:00（免费预约）",
                "highlights": "湖光山色中的老馆陈列 · 晴天可顺路沿苏堤/北山街散步",
            },
            {
                "id": "HZ_POI_07",
                "name": "满觉陇茶室与桂雨山房轻徒步",
                "category": "自然慢游",
                "tags": ["自然", "慢游", "茶室", "舒缓", "景点"],
                "indoor": False,
                "district": "西湖区·满觉陇片区",
                "subway_station": "地铁3号线黄龙洞站接驳公交",
                "location": "120.1306,30.2195",
                "rating": 4.8,
                "avg_cost": 68,
                "duration_hours": 2.0,
                "open_hours": "09:00-18:30",
                "highlights": "品龙井茶歇 · 远离主景区喧嚣 · 适合晴天上午慢游",
            },
            {
                "id": "HZ_POI_08",
                "name": "定安路/凤起路地铁沿线设计感精品酒店",
                "category": "住宿",
                "tags": ["住宿", "酒店", "地铁", "上城区"],
                "indoor": True,
                "district": "上城区·地铁1号线沿线",
                "subway_station": "地铁1号线定安路站",
                "location": "120.1665,30.2468",
                "rating": 4.7,
                "avg_cost": 360,
                "duration_hours": 12.0,
                "open_hours": "24小时",
                "highlights": "1号线/5号线换乘便捷 · 串联西湖、美术馆与运河少折返",
            },
        ],
    },
    "成都": {
        "adcode": "510100",
        "city": "成都",
        "live": {
            "weather": "多云",
            "temperature": "19",
            "wind_direction": "南",
            "wind_power": "2级",
            "humidity": "68%",
        },
        "forecasts": [
            {
                "day": "Day 1",
                "day_weather": "多云",
                "night_weather": "阴",
                "temp_low": 15,
                "temp_high": 22,
                "rain_risk": "low",
                "tip": "微风舒适，适合公园喝茶、逛展与慢节奏街头觅食。",
            },
            {
                "day": "Day 2",
                "day_weather": "小雨转阴",
                "night_weather": "阴",
                "temp_low": 14,
                "temp_high": 19,
                "rain_risk": "high",
                "tip": "午后可能有小雨，建议安排室内博物馆、书店与咖啡馆。",
            },
            {
                "day": "Day 3",
                "day_weather": "多云转晴",
                "night_weather": "多云",
                "temp_low": 16,
                "temp_high": 23,
                "rain_risk": "low",
                "tip": "光线柔和，适合东郊记忆或玉林片区 Citywalk。",
            },
        ],
        "pois": [
            {
                "id": "CD_POI_01",
                "name": "成都博物馆（天府广场西侧）",
                "category": "展馆",
                "tags": ["看展", "博物馆", "艺术", "室内", "景点"],
                "indoor": True,
                "district": "青羊区·天府广场片区",
                "subway_station": "地铁1/2号线天府广场站",
                "location": "104.0628,30.6574",
                "rating": 4.9,
                "avg_cost": 0,
                "duration_hours": 2.0,
                "open_hours": "09:00-17:00（免费预约）",
                "highlights": "皮影与巴蜀历史特展 · 地铁直达 · 室内避雨极佳",
            },
            {
                "id": "CD_POI_02",
                "name": "人民公园鹤鸣茶社与地道非辣小吃（钟水饺/赖汤圆/蛋烘糕）",
                "category": "地道小吃",
                "tags": ["小吃", "美食", "不辣", "舒缓", "茶馆", "景点"],
                "indoor": False,
                "district": "青羊区·人民公园片区",
                "subway_station": "地铁2号线人民公园站",
                "location": "104.0558,30.6578",
                "rating": 4.8,
                "avg_cost": 45,
                "duration_hours": 2.0,
                "open_hours": "08:00-21:00",
                "highlights": "竹椅盖碗茶 · 甜水面微辣/清汤抄手/奶油肉松蛋烘糕可选不辣",
            },
            {
                "id": "CD_POI_03",
                "name": "玉林路独立室内咖啡馆与菜市小食",
                "category": "咖啡馆",
                "tags": ["咖啡", "咖啡馆", "室内", "小吃", "citywalk", "舒缓"],
                "indoor": True,
                "district": "武侯区·玉林片区",
                "subway_station": "地铁8号线芳草街站",
                "location": "104.0575,30.6305",
                "rating": 4.8,
                "avg_cost": 42,
                "duration_hours": 1.5,
                "open_hours": "10:00-21:30",
                "highlights": "社区烟火气与独立烘焙咖啡 · 雨天室内小憩",
            },
            {
                "id": "CD_POI_04",
                "name": "方所书店（太古里地下室内空间）与大慈寺片区",
                "category": "展馆与书店",
                "tags": ["看展", "书店", "室内", "咖啡馆", "艺术"],
                "indoor": True,
                "district": "锦江区·春熙路太古里片区",
                "subway_station": "地铁2/3号线春熙路站",
                "location": "104.0816,30.6526",
                "rating": 4.8,
                "avg_cost": 40,
                "duration_hours": 1.5,
                "open_hours": "10:00-22:00",
                "highlights": "高挑工业美学室内书店 · 全天候避雨",
            },
            {
                "id": "CD_POI_05",
                "name": "青羊区/宽窄巷子地铁沿线精品民宿",
                "category": "住宿",
                "tags": ["住宿", "酒店", "地铁"],
                "indoor": True,
                "district": "青羊区·地铁2号线沿线",
                "subway_station": "地铁2号线通惠门站",
                "location": "104.0510,30.6625",
                "rating": 4.7,
                "avg_cost": 320,
                "duration_hours": 12.0,
                "open_hours": "24小时",
                "highlights": "2号线串联天府广场、人民公园与春熙路零折返",
            },
        ],
    },
    "大理": {
        "adcode": "532900",
        "city": "大理",
        "live": {
            "weather": "晴",
            "temperature": "21",
            "wind_direction": "西南",
            "wind_power": "3级",
            "humidity": "46%",
        },
        "forecasts": [
            {
                "day": "Day 1",
                "day_weather": "晴",
                "night_weather": "晴",
                "temp_low": 12,
                "temp_high": 24,
                "rain_risk": "low",
                "tip": "晴朗通透、紫外线较强，注意防晒与早晚加外套。",
            },
            {
                "day": "Day 2",
                "day_weather": "晴转多云",
                "night_weather": "多云",
                "temp_low": 13,
                "temp_high": 23,
                "rain_risk": "low",
                "tip": "适合洱海生态廊道骑行与喜洲古镇慢游。",
            },
            {
                "day": "Day 3",
                "day_weather": "晴",
                "night_weather": "晴",
                "temp_low": 12,
                "temp_high": 25,
                "rain_risk": "low",
                "tip": "清晨龙龛码头看日出，午后古城咖啡馆舒缓收尾。",
            },
        ],
        "pois": [
            {
                "id": "DL_POI_01",
                "name": "洱海生态廊道·龙龛码头至才村段",
                "category": "自然慢游",
                "tags": ["洱海", "自然", "慢游", "舒缓", "景点"],
                "indoor": False,
                "district": "大理市·洱海西岸",
                "subway_station": "环海西路生态接驳电瓶车",
                "location": "100.1895,25.7102",
                "rating": 4.9,
                "avg_cost": 20,
                "duration_hours": 2.5,
                "open_hours": "全天开放",
                "highlights": "红杉与湖面晨光 · 共享单车/电瓶车慢行不累人",
            },
            {
                "id": "DL_POI_02",
                "name": "大理床单厂艺术区与独立室内咖啡馆",
                "category": "展馆与咖啡",
                "tags": ["看展", "艺术", "咖啡馆", "室内", "文创"],
                "indoor": True,
                "district": "大理市·古城南门片区",
                "subway_station": "古城南门步行8分钟",
                "location": "100.1632,25.6890",
                "rating": 4.7,
                "avg_cost": 45,
                "duration_hours": 1.5,
                "open_hours": "10:00-20:00",
                "highlights": "旧厂房独立艺术展与云南小粒手冲咖啡 · 室内遮阳避风",
            },
            {
                "id": "DL_POI_03",
                "name": "喜洲古镇稻田与地道白族破酥粑粑/饵丝",
                "category": "地道小吃",
                "tags": ["小吃", "美食", "慢游", "古镇", "景点"],
                "indoor": False,
                "district": "大理市·喜洲片区",
                "subway_station": "大理古城北门直通车35分钟",
                "location": "100.1328,25.8535",
                "rating": 4.8,
                "avg_cost": 48,
                "duration_hours": 3.0,
                "open_hours": "全天开放",
                "highlights": "现烤甜咸破酥粑粑、酸辣鱼/清汤菌锅可选",
            },
            {
                "id": "DL_POI_04",
                "name": "洱海西岸才村/龙龛海景设计民宿",
                "category": "住宿",
                "tags": ["住宿", "海景民宿", "民宿"],
                "indoor": True,
                "district": "大理市·洱海西岸",
                "subway_station": "步行3分钟可达洱海生态廊道",
                "location": "100.1910,25.7150",
                "rating": 4.8,
                "avg_cost": 460,
                "duration_hours": 12.0,
                "open_hours": "24小时",
                "highlights": "推窗见苍山洱海 · 含双早与古城接送",
            },
        ],
    },
}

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


def normalize_city_name(city: str) -> str:
    cleaned = city.strip().rstrip("市")
    return cleaned or "杭州"


def build_mock_city_dataset(city: str) -> dict[str, Any]:
    """返回指定城市的 Mock 数据集；未内置城市自动生成结构一致的确定性旅行数据。"""
    norm = normalize_city_name(city)
    if norm in _CITY_DATASETS:
        return _CITY_DATASETS[norm]

    return {
        "adcode": "000000",
        "city": norm,
        "live": {
            "weather": "多云转小雨",
            "temperature": "19",
            "wind_direction": "东南",
            "wind_power": "2级",
            "humidity": "72%",
        },
        "forecasts": [
            {
                "day": "Day 1",
                "day_weather": "小雨",
                "night_weather": "阴",
                "temp_low": 16,
                "temp_high": 22,
                "rain_risk": "high",
                "tip": f"{norm}首日有小雨，建议优先游览室内博物馆、美术馆与老街美食堂食。",
            },
            {
                "day": "Day 2",
                "day_weather": "多云转晴",
                "night_weather": "晴",
                "temp_low": 17,
                "temp_high": 24,
                "rain_risk": "low",
                "tip": f"{norm}次日放晴，适合核心地标漫步与街区 Citywalk。",
            },
            {
                "day": "Day 3",
                "day_weather": "晴",
                "night_weather": "多云",
                "temp_low": 17,
                "temp_high": 25,
                "rain_risk": "low",
                "tip": "天气晴好，适合公园慢游、独立咖啡馆小憩后返程。",
            },
        ],
        "pois": [
            {
                "id": f"{norm}_POI_01",
                "name": f"{norm}市博物馆（艺术与历史主馆）",
                "category": "展馆",
                "tags": ["看展", "博物馆", "艺术", "室内", "景点"],
                "indoor": True,
                "district": f"{norm}核心文化片区",
                "subway_station": "地铁1号线文化广场站",
                "location": "116.4000,39.9000",
                "rating": 4.8,
                "avg_cost": 0,
                "duration_hours": 2.0,
                "open_hours": "09:00-17:00（免费预约）",
                "highlights": "免费预约 · 常设与临展丰富 · 室内避雨首选",
            },
            {
                "id": f"{norm}_POI_02",
                "name": f"{norm}老城烟火地道小吃街",
                "category": "地道小吃",
                "tags": ["小吃", "美食", "老字号", "不辣", "室内"],
                "indoor": True,
                "district": f"{norm}老城核心片区",
                "subway_station": "地铁1号线老城门站",
                "location": "116.4080,39.9040",
                "rating": 4.7,
                "avg_cost": 45,
                "duration_hours": 1.2,
                "open_hours": "09:00-22:00",
                "highlights": f"汇聚{norm}本地非遗老字号与清淡风味小吃",
            },
            {
                "id": f"{norm}_POI_03",
                "name": f"{norm}老街独立室内咖啡馆与书屋",
                "category": "咖啡馆",
                "tags": ["咖啡", "咖啡馆", "室内", "舒缓", "避雨"],
                "indoor": True,
                "district": f"{norm}老城核心片区",
                "subway_station": "地铁1号线老城门站",
                "location": "116.4100,39.9060",
                "rating": 4.8,
                "avg_cost": 42,
                "duration_hours": 1.5,
                "open_hours": "09:30-21:00",
                "highlights": "安静室内空间 · 精品手冲与本地特色甜点",
            },
            {
                "id": f"{norm}_POI_04",
                "name": f"{norm}滨水生态公园与历史漫步带",
                "category": "自然慢游",
                "tags": ["自然", "慢游", "citywalk", "景点"],
                "indoor": False,
                "district": f"{norm}滨水片区",
                "subway_station": "地铁2号线滨水公园站",
                "location": "116.4180,39.9120",
                "rating": 4.7,
                "avg_cost": 0,
                "duration_hours": 2.0,
                "open_hours": "全天开放",
                "highlights": "开阔水岸步道 · 晴天漫步不走回头路",
            },
            {
                "id": f"{norm}_POI_05",
                "name": f"{norm}地铁1号线核心区精品酒店",
                "category": "住宿",
                "tags": ["住宿", "酒店", "地铁"],
                "indoor": True,
                "district": f"{norm}老城核心片区",
                "subway_station": "地铁1号线老城门站",
                "location": "116.4050,39.9030",
                "rating": 4.7,
                "avg_cost": 340,
                "duration_hours": 12.0,
                "open_hours": "24小时",
                "highlights": "地铁换乘便利 · 减少跨区折返",
            },
        ],
    }


def _format_weather_trend(forecasts: list[dict[str, Any]]) -> str:
    """将多日天气合并为自然、无重复（绝不出现『晴转晴转多云』）的趋势描述。"""
    tokens: list[str] = []
    for fc in forecasts:
        raw = str(fc.get("day_weather", "")).strip()
        for part in raw.split("转"):
            p = part.strip()
            if p and (not tokens or tokens[-1] != p):
                tokens.append(p)
    if not tokens:
        return "适宜出行"
    if len(tokens) == 1:
        return tokens[0]
    if len(tokens) == 2:
        return f"{tokens[0]}转{tokens[1]}"
    if tokens[0] == tokens[-1] == "晴" and len(tokens) == 3:
        return f"晴间{tokens[1]}"
    if "小雨" in tokens and tokens[-1] == "晴":
        return "小雨转晴" if tokens[0] == "小雨" else f"{tokens[0]}间小雨转晴"
    return f"{tokens[0]}转{tokens[-1]}"


def mock_weather_query(city: str) -> dict[str, Any]:
    ds = build_mock_city_dataset(city)
    forecasts = ds["forecasts"]
    low_temp = min(int(f["temp_low"]) for f in forecasts)
    high_temp = max(int(f["temp_high"]) for f in forecasts)
    trend = _format_weather_trend(forecasts)
    return {
        "ok": True,
        "source": "amap_mock",
        "city": ds["city"],
        "adcode": ds["adcode"],
        "live": ds["live"],
        "forecasts": forecasts,
        "summary": f"{ds['city']}未来3日天气：{trend}，{low_temp}~{high_temp}°C",
    }


def mock_poi_search(
    city: str,
    keywords: str = "",
    *,
    indoor_only: bool = False,
    limit: int = 6,
) -> dict[str, Any]:
    ds = build_mock_city_dataset(city)
    all_pois: list[dict[str, Any]] = list(ds["pois"])
    kw_lower = keywords.strip().lower()

    if indoor_only:
        all_pois = [p for p in all_pois if p.get("indoor")]

    def _score(poi: dict[str, Any]) -> tuple[int, float]:
        if not kw_lower:
            return (1, float(poi.get("rating", 4.5)))
        haystack = " ".join(
            [
                str(poi.get("name", "")),
                str(poi.get("category", "")),
                str(poi.get("highlights", "")),
                " ".join(str(t) for t in poi.get("tags", [])),
            ]
        ).lower()
        hits = 0
        for token in (
            "咖啡",
            "展",
            "美术馆",
            "博物馆",
            "小吃",
            "美食",
            "室内",
            "自然",
            "慢游",
            "茶",
            "住宿",
            "民宿",
            "酒店",
            "海景",
            "citywalk",
        ):
            if token in kw_lower and token in haystack:
                hits += 3
        for part in kw_lower.replace("、", " ").replace(",", " ").split():
            if part and part in haystack:
                hits += 2
        if indoor_only and poi.get("indoor"):
            hits += 1
        return (hits, float(poi.get("rating", 4.5)))

    ranked = sorted(all_pois, key=_score, reverse=True)
    matched = [p for p in ranked if _score(p)[0] > 0] if kw_lower else ranked
    selected = (matched or ranked)[: max(1, min(limit, 10))]
    return {
        "ok": True,
        "source": "amap_mock",
        "city": ds["city"],
        "keywords": keywords,
        "indoor_only": indoor_only,
        "count": len(selected),
        "pois": selected,
    }


def mock_around_search(
    location: str,
    keywords: str = "",
    *,
    city: str = "",
    radius: int = 3000,
) -> dict[str, Any]:
    inferred_city = city.strip() or "杭州"
    if not city.strip():
        for c in _KNOWN_CITIES:
            if c in location:
                inferred_city = c
                break
    res = mock_poi_search(inferred_city, keywords=keywords, limit=4)
    res["center_location"] = location
    res["radius_meters"] = radius
    return res


def mock_direction_plan(
    origin: str,
    destination: str,
    city: str,
    *,
    mode: str = "transit",
) -> dict[str, Any]:
    norm_city = normalize_city_name(city)
    mode_norm = mode.strip().lower()
    if mode_norm == "walking":
        return {
            "ok": True,
            "source": "amap_mock",
            "city": norm_city,
            "mode": "walking",
            "origin": origin,
            "destination": destination,
            "distance_km": 1.1,
            "duration_minutes": 14,
            "estimated_cost": 0,
            "route_summary": f"从{origin}沿林荫步道步行约 14 分钟（1.1 公里）直达{destination}，沿途平缓无折返。",
        }
    if mode_norm == "driving":
        return {
            "ok": True,
            "source": "amap_mock",
            "city": norm_city,
            "mode": "driving",
            "origin": origin,
            "destination": destination,
            "distance_km": 6.4,
            "duration_minutes": 18,
            "estimated_cost": 22,
            "route_summary": f"打车/自驾从{origin}至{destination}约 18 分钟（6.4 公里），预估车费约 ¥22。",
        }
    non_subway_cities = {"大理", "丽江", "三亚", "桂林", "泉州"}
    if norm_city in non_subway_cities:
        return {
            "ok": True,
            "source": "amap_mock",
            "city": norm_city,
            "mode": "transit",
            "origin": origin,
            "destination": destination,
            "distance_km": 6.0,
            "duration_minutes": 20,
            "estimated_cost": 5,
            "subway_line": "景区接驳专线 / 城市公交直达",
            "route_summary": (
                f"从{origin}乘接驳专线直达{destination}，全程约 20 分钟（票价 ¥5），"
                "同片区串联无跨区折返。"
            ),
        }
    return {
        "ok": True,
        "source": "amap_mock",
        "city": norm_city,
        "mode": "transit",
        "origin": origin,
        "destination": destination,
        "distance_km": 5.2,
        "duration_minutes": 22,
        "estimated_cost": 3,
        "subway_line": "地铁1号线 / 5号线直达",
        "route_summary": (
            f"从{origin}乘地铁直达{destination}，全程约 22 分钟（含步行接驳 7 分钟，票价 ¥3），"
            "同片区串联无跨城折返。"
        ),
    }
