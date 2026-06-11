"""各省区域环境指标与历史趋势（整合自 SmartAgriHub，按省份差异化）"""

import hashlib
from datetime import datetime

FULL_MONTHS = [f"{i}月" for i in range(1, 13)]
MONTHS = FULL_MONTHS

# 月降水权重（夏季偏多）
RAIN_WEIGHTS = [0.5, 0.6, 0.9, 1.2, 1.5, 1.8, 2.0, 1.7, 1.2, 0.8, 0.6, 0.4]
SEASONAL_TEMP_OFFSET = [-8, -6, -2, 4, 10, 14, 18, 17, 12, 6, 0, -6]

# 各省示范点与主产作物（与前端 PROVINCE_DATA 对应）
PROVINCE_META = {
    "北京": {"spot": "北京 - 大兴区 - 农业示范园", "crop": "冬小麦", "crop_en": "Winter Wheat"},
    "天津": {"spot": "天津 - 蓟州区 - 生态农业站", "crop": "水稻", "crop_en": "Rice"},
    "河北": {"spot": "河北 - 石家庄 - 华北粮食主产区", "crop": "冬小麦", "crop_en": "Winter Wheat"},
    "山西": {"spot": "山西 - 晋中 - 旱作农业示范区", "crop": "小米", "crop_en": "Millet"},
    "内蒙古": {"spot": "内蒙古 - 呼和浩特 - 农牧交错带", "crop": "春小麦", "crop_en": "Spring Wheat"},
    "辽宁": {"spot": "辽宁 - 沈阳 - 东北玉米带", "crop": "玉米", "crop_en": "Corn"},
    "吉林": {"spot": "吉林 - 长春 - 黄金玉米带", "crop": "玉米", "crop_en": "Corn"},
    "黑龙江": {"spot": "黑龙江 - 哈尔滨 - 大豆主产区", "crop": "大豆", "crop_en": "Soybean"},
    "上海": {"spot": "上海 - 崇明区 - 都市农业站", "crop": "水稻", "crop_en": "Rice"},
    "江苏": {"spot": "江苏 - 南京 - 江淮平原示范区", "crop": "水稻", "crop_en": "Rice"},
    "浙江": {"spot": "浙江 - 杭州 - 江南水乡观测点", "crop": "水稻", "crop_en": "Rice"},
    "安徽": {"spot": "安徽 - 合肥 - 淮河流域观测站", "crop": "水稻", "crop_en": "Rice"},
    "福建": {"spot": "福建 - 福州 - 丘陵茶果区", "crop": "水稻", "crop_en": "Rice"},
    "江西": {"spot": "江西 - 南昌 - 鄱阳湖平原", "crop": "水稻", "crop_en": "Rice"},
    "山东": {"spot": "山东 - 济南 - 黄淮海平原", "crop": "冬小麦", "crop_en": "Winter Wheat"},
    "河南": {"spot": "河南 - 郑州 - 小麦主产省", "crop": "冬小麦", "crop_en": "Winter Wheat"},
    "湖北": {"spot": "湖北 - 武汉 - 华中农业大学科学观测站", "crop": "油菜", "crop_en": "Rapeseed"},
    "湖南": {"spot": "湖南 - 长沙 - 洞庭湖双季稻区", "crop": "水稻", "crop_en": "Rice"},
    "广东": {"spot": "广东 - 广州 - 华南双季稻区", "crop": "水稻", "crop_en": "Rice"},
    "广西": {"spot": "广西 - 南宁 - 甘蔗主产区", "crop": "水稻", "crop_en": "Rice"},
    "海南": {"spot": "海南 - 海口 - 热带高效农业区", "crop": "水稻", "crop_en": "Rice"},
    "重庆": {"spot": "重庆 - 江津 - 长江上游柑橘区", "crop": "水稻", "crop_en": "Rice"},
    "四川": {"spot": "四川 - 成都 - 天府平原示范区", "crop": "水稻", "crop_en": "Rice"},
    "贵州": {"spot": "贵州 - 贵阳 - 喀斯特特色农业区", "crop": "水稻", "crop_en": "Rice"},
    "云南": {"spot": "云南 - 昆明 - 高原特色农业站", "crop": "水稻", "crop_en": "Rice"},
    "西藏": {"spot": "西藏 - 拉萨 - 高寒农业观测点", "crop": "青稞", "crop_en": "Highland Barley"},
    "陕西": {"spot": "陕西 - 西安 - 关中平原", "crop": "小麦", "crop_en": "Wheat"},
    "甘肃": {"spot": "甘肃 - 兰州 - 河西走廊灌区", "crop": "小麦", "crop_en": "Wheat"},
    "青海": {"spot": "青海 - 西宁 - 高原农牧区", "crop": "青稞", "crop_en": "Highland Barley"},
    "宁夏": {"spot": "宁夏 - 银川 - 河套灌区", "crop": "小麦", "crop_en": "Wheat"},
    "新疆": {"spot": "新疆 - 乌鲁木齐 - 绿洲棉花基地", "crop": "棉花", "crop_en": "Cotton"},
    "台湾": {"spot": "台湾 - 台北 - 热带作物区", "crop": "水稻", "crop_en": "Rice"},
    "香港": {"spot": "香港 - 新界 - 都市农业点", "crop": "蔬菜", "crop_en": "Vegetable"},
    "澳门": {"spot": "澳门 - 路氹 - 微型农业点", "crop": "蔬菜", "crop_en": "Vegetable"},
}

# 各省气候基准（用于生成模拟实时/历史数据）
PROVINCE_CLIMATE = {
    "北京": {"temp_mid": 11, "rain_annual": 600, "humidity": 55},
    "天津": {"temp_mid": 12, "rain_annual": 550, "humidity": 58},
    "河北": {"temp_mid": 12, "rain_annual": 500, "humidity": 60},
    "山西": {"temp_mid": 10, "rain_annual": 450, "humidity": 55},
    "内蒙古": {"temp_mid": 6, "rain_annual": 300, "humidity": 45},
    "辽宁": {"temp_mid": 9, "rain_annual": 700, "humidity": 62},
    "吉林": {"temp_mid": 6, "rain_annual": 600, "humidity": 60},
    "黑龙江": {"temp_mid": 2, "rain_annual": 550, "humidity": 58},
    "上海": {"temp_mid": 16, "rain_annual": 1100, "humidity": 72},
    "江苏": {"temp_mid": 15, "rain_annual": 1000, "humidity": 70},
    "浙江": {"temp_mid": 17, "rain_annual": 1400, "humidity": 75},
    "安徽": {"temp_mid": 15, "rain_annual": 1000, "humidity": 68},
    "福建": {"temp_mid": 19, "rain_annual": 1500, "humidity": 78},
    "江西": {"temp_mid": 17, "rain_annual": 1500, "humidity": 76},
    "山东": {"temp_mid": 13, "rain_annual": 700, "humidity": 62},
    "河南": {"temp_mid": 14, "rain_annual": 800, "humidity": 65},
    "湖北": {"temp_mid": 16, "rain_annual": 1200, "humidity": 65},
    "湖南": {"temp_mid": 17, "rain_annual": 1400, "humidity": 72},
    "广东": {"temp_mid": 22, "rain_annual": 1800, "humidity": 78},
    "广西": {"temp_mid": 20, "rain_annual": 1500, "humidity": 76},
    "海南": {"temp_mid": 24, "rain_annual": 2000, "humidity": 82},
    "重庆": {"temp_mid": 17, "rain_annual": 1200, "humidity": 74},
    "四川": {"temp_mid": 16, "rain_annual": 1000, "humidity": 70},
    "贵州": {"temp_mid": 15, "rain_annual": 1200, "humidity": 75},
    "云南": {"temp_mid": 16, "rain_annual": 1000, "humidity": 68},
    "西藏": {"temp_mid": 8, "rain_annual": 400, "humidity": 45},
    "陕西": {"temp_mid": 13, "rain_annual": 600, "humidity": 58},
    "甘肃": {"temp_mid": 10, "rain_annual": 350, "humidity": 48},
    "青海": {"temp_mid": 4, "rain_annual": 400, "humidity": 50},
    "宁夏": {"temp_mid": 9, "rain_annual": 280, "humidity": 52},
    "新疆": {"temp_mid": 10, "rain_annual": 200, "humidity": 40},
    "台湾": {"temp_mid": 22, "rain_annual": 2200, "humidity": 80},
    "香港": {"temp_mid": 23, "rain_annual": 2400, "humidity": 82},
    "澳门": {"temp_mid": 23, "rain_annual": 2000, "humidity": 80},
}

WEATHER_TYPES = ["晴", "多云", "阴", "小雨", "阵雨"]


def _seed(province: str) -> int:
    return int(hashlib.md5(province.encode("utf-8")).hexdigest()[:8], 16)


def get_available_years() -> list[int]:
    current = datetime.now().year
    return list(range(current - 9, current + 1))


def get_months_through_for_year(year: int) -> int:
    """当前年只返回到本月；历史年份返回 12 个月。"""
    now = datetime.now()
    if year < now.year:
        return 12
    if year == now.year:
        return now.month
    return 0


def get_yearly_climate_trends(
    province: str,
    year: int,
    location_key: str | None = None,
    temp_offset: int = 0,
) -> dict:
    """按省份/位置与年份生成降水与温度序列；当前年仅到本月，不编造未来月份。"""
    province_key = _normalize_province_name(province) or province or "全国"
    climate = PROVINCE_CLIMATE.get(province_key, {"temp_mid": 15, "rain_annual": 900, "humidity": 65})
    lk = location_key or province_key
    seed = _seed(f"{lk}:{year}")

    available = get_available_years()
    if year not in available:
        year = available[-1]

    months_through = get_months_through_for_year(year)
    if months_through <= 0:
        months_through = 1

    rain_annual = climate["rain_annual"] * (0.88 + (seed % 24) / 100)
    year_factor = 0.88 + ((year * 13 + seed) % 27) / 100
    temp_base = climate["temp_mid"]
    weights_sum = sum(RAIN_WEIGHTS)

    warming = (year - (available[0])) * 0.08 * ((seed % 3) - 1)

    precipitation = []
    temperatures = []
    for i in range(months_through):
        s = (seed + i * 7919) % 1000
        temp = round(
            temp_base + SEASONAL_TEMP_OFFSET[i] + (s % 5) - 2 + temp_offset + warming
        )
        rain_month = rain_annual * year_factor * RAIN_WEIGHTS[i] / weights_sum
        rain = round(rain_month * (0.88 + (s % 24) / 100), 1)
        precipitation.append(max(rain, 0.0))
        temperatures.append(temp)

    is_partial = months_through < 12
    return {
        "year": year,
        "months": FULL_MONTHS[:months_through],
        "precipitation_trend": precipitation,
        "temperatures_trend": temperatures,
        "available_years": available,
        "selected_year": year,
        "through_month": months_through,
        "is_partial_year": is_partial,
        "data_note": f"截至{months_through}月" if is_partial else "全年",
    }


def _gen_trends(province: str, climate: dict, seed: int | None = None, year: int | None = None) -> dict:
    if year is None:
        year = datetime.now().year
    location_key = f"{province}:{seed}" if seed is not None else province
    yearly = get_yearly_climate_trends(province, year, location_key=location_key)
    n = min(6, len(yearly["precipitation_trend"]))
    soil_moisture = [
        round(18 + yearly["precipitation_trend"][i] / 12 + i * 0.5)
        for i in range(n)
    ]
    yearly["soil_moisture_trend"] = soil_moisture
    return yearly


def _recommend_crop(province: str, meta: dict, humidity: int, soil: int) -> str:
    crop = meta["crop"]
    if province == "湖北":
        if humidity > 60:
            return "当前墒情良好，极度适合：江汉平原优质水稻、莲藕"
        return "当前气候偏干，建议种植：耐旱大豆、或开启喷灌系统"
    if humidity > 65:
        return f"当前墒情良好（{soil}%），适合 {province} 主产作物：{crop} 及配套轮作方案"
    if humidity < 45:
        return f"当前气候偏干（墒情 {soil}%），建议 {province} 优先种植耐旱作物或启用灌溉"
    return f"{province} 当前条件适宜 {crop} 生长，可按区域规划安排农事活动"


def _normalize_province_name(province: str) -> str:
    if not province:
        return ""
    p = province.replace("壮族", "").replace("回族", "").replace("维吾尔", "")
    for suffix in ("省", "市", "自治区", "特别行政区"):
        if p.endswith(suffix):
            p = p[: -len(suffix)]
    return p


def get_location_stats(
    province: str,
    district: str = "",
    city: str = "",
    formatted_address: str = "",
    lng: float | None = None,
    lat: float | None = None,
    weather: str | None = None,
    temperature: str | None = None,
    humidity: str | None = None,
    crop: str | None = None,
    crop_en: str | None = None,
    crops: list | None = None,
    crop_info_text: str | None = None,
) -> dict:
    """按地图点击的区县级位置生成环境指标与趋势（与 SmartAgriHub 弹窗联动）。"""
    province_key = _normalize_province_name(province)
    meta = PROVINCE_META.get(province_key, {
        "spot": f"{province_key} - 农业观测点",
        "crop": "水稻",
        "crop_en": "Rice",
    })
    climate = PROVINCE_CLIMATE.get(province_key, {"temp_mid": 15, "rain_annual": 900, "humidity": 65})

    location_label = district or city or province_key
    location_key = f"{province_key}:{location_label}:{lng or 0:.2f}:{lat or 0:.2f}"
    seed = _seed(location_key)

    try:
        temp_val = int(float(str(temperature).replace("℃", "").strip())) if temperature else None
    except (TypeError, ValueError):
        temp_val = None

    if temp_val is None:
        temp_val = climate["temp_mid"] + (seed % 7) - 3

    if humidity:
        hum_str = str(humidity).replace("%", "").strip()
        try:
            hum_val = int(float(hum_str))
        except ValueError:
            hum_val = climate["humidity"]
    else:
        hum_val = min(95, climate["humidity"] + (seed % 11) - 5)

    soil = 22 + (seed % 16)
    weather_text = weather or WEATHER_TYPES[seed % len(WEATHER_TYPES)]

    crop_name = crop or meta["crop"]
    crop_en_name = crop_en or meta["crop_en"]
    crop_list = crops or [crop_name]

    if crop_info_text:
        recommend = crop_info_text
    elif hum_val > 65:
        recommend = f"当前墒情良好（{soil}%），{location_label} 适宜：{ '、'.join(crop_list[:3]) }"
    elif hum_val < 45:
        recommend = f"当前气候偏干（墒情 {soil}%），建议 {location_label} 优先耐旱作物或灌溉"
    else:
        recommend = f"{location_label} 当前条件适宜 {crop_name} 及 {'、'.join(crop_list[:3])} 种植"

    trends = _gen_trends(location_key, climate, seed)
    if temp_val is not None:
        offset = temp_val - climate["temp_mid"]
        trends["temperatures_trend"] = [t + offset for t in trends["temperatures_trend"]]

    spot = formatted_address or f"{province_key} - {location_label} - 县级农情观测网格"

    return {
        "province": province_key,
        "district": location_label,
        "spot_name": spot,
        "weather_data": {
            "weather": weather_text,
            "temperature": str(temp_val),
            "humidity": f"{hum_val}%",
            "soil_moisture": f"{soil}%",
        },
        "crop_info": {
            "name": crop_name,
            "name_en": crop_en_name,
        },
        "recommend_crop": recommend,
        **trends,
    }


def get_region_stats(province: str) -> dict:
    province = (province or "").strip()
    meta = PROVINCE_META.get(province, {
        "spot": f"{province} - 农业观测点",
        "crop": "水稻",
        "crop_en": "Rice",
    })
    climate = PROVINCE_CLIMATE.get(province, {"temp_mid": 15, "rain_annual": 900, "humidity": 65})

    seed = _seed(province or "全国")
    temp = climate["temp_mid"] + (seed % 7) - 3
    humidity = min(95, climate["humidity"] + (seed % 11) - 5)
    soil = 22 + (seed % 16)
    weather = WEATHER_TYPES[seed % len(WEATHER_TYPES)]

    trends = _gen_trends(province or "全国", climate)
    recommend = _recommend_crop(province, meta, humidity, soil)

    return {
        "province": province,
        "spot_name": meta["spot"],
        "weather_data": {
            "weather": weather,
            "temperature": str(temp),
            "humidity": f"{humidity}%",
            "soil_moisture": f"{soil}%",
        },
        "crop_info": {
            "name": meta["crop"],
            "name_en": meta["crop_en"],
        },
        "recommend_crop": recommend,
        **trends,
    }
