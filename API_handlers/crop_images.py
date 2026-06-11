"""作物实景图：优先本地 JPG，启动时尝试联网下载，失败则使用 SVG 兜底"""
import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CROP_DIR = os.path.join(BASE_DIR, "static", "images", "crops")
MIN_JPG_BYTES = 5000
DOWNLOAD_TIMEOUT = 8
DOWNLOAD_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "image/avif,image/webp,image/apng,image/jpeg,image/*,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
# 每种作物 1~2 张真实田间/作物照片（Wikimedia Commons，可热链）
CROP_IMAGE_SOURCES = {
    "rice": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b0/Rice_plants.jpg/640px-Rice_plants.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1f/Rice_harvest_India.jpg/640px-Rice_harvest_India.jpg",
    ],
    "wheat": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/96/Wheat_1002610.jpg/640px-Wheat_1002610.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a2/Wheat_field_ancient.jpg/640px-Wheat_field_ancient.jpg",
    ],
    "corn": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/99/Maize_field_in_Spring.jpg/640px-Maize_field_in_Spring.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/5/51/Maize_fields_in_India.jpg/640px-Maize_fields_in_India.jpg",
    ],
    "soybean": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5d/Soybean_variety_016.jpg/640px-Soybean_variety_016.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/d/d4/Soybean_plant.jpg/640px-Soybean_plant.jpg",
    ],
    "cotton": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b7/Cotton_field_-_Telangana.jpg/640px-Cotton_field_-_Telangana.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4c/Gossypium_hirsutum%2C_cotton_field%2C_Texas%2C_USA.jpg/640px-Gossypium_hirsutum%2C_cotton_field%2C_Texas%2C_USA.jpg",
    ],
    "rapeseed": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6f/Raps_%28Brassica_napus%29_1.jpg/640px-Raps_%28Brassica_napus%29_1.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/3/39/Rapeseed_field.jpg/640px-Rapeseed_field.jpg",
    ],
    "tea": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/f/f3/Tea_plantation_in_Ciwidey%2C_Indonesia.jpg/640px-Tea_plantation_in_Ciwidey%2C_Indonesia.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2d/Tea_fields.jpg/640px-Tea_fields.jpg",
    ],
    "citrus": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/43/Ambersweet_oranges.jpg/640px-Ambersweet_oranges.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c4/OrangeTree.jpg/640px-OrangeTree.jpg",
    ],
    "peanut": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/94/Arachis_hypogaea_%28peanut%29_pods.jpg/640px-Arachis_hypogaea_%28peanut%29_pods.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9b/Peanut_plant.jpg/640px-Peanut_plant.jpg",
    ],
    "apple": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/15/Red_Apple.jpg/640px-Red_Apple.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a6/Pink_lady_and_cross_section.jpg/640px-Pink_lady_and_cross_section.jpg",
    ],
    "potato": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Patates.jpg/640px-Patates.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4a/Potato_plants.jpg/640px-Potato_plants.jpg",
    ],
    "grape": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6e/Grape_vineyard_in_Sicily.jpg/640px-Grape_vineyard_in_Sicily.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/3/31/Vineyard_in_Firenze.jpg/640px-Vineyard_in_Firenze.jpg",
    ],
    "sugarcane": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6a/Sugarcane_field.jpg/640px-Sugarcane_field.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5e/Sugar_cane_field_in_Mauritius.jpg/640px-Sugar_cane_field_in_Mauritius.jpg",
    ],
    "vegetable": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Culinary_vegetables.jpg/640px-Culinary_vegetables.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/8/89/Tomato_je.jpg/640px-Tomato_je.jpg",
    ],
    "millet": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7e/Foxtail_millet_in_the_field.jpg/640px-Foxtail_millet_in_the_field.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/96/Wheat_1002610.jpg/640px-Wheat_1002610.jpg",
    ],
    "barley": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Barley.jpg/640px-Barley.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/96/Wheat_1002610.jpg/640px-Wheat_1002610.jpg",
    ],
    "lychee": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4c/Litchi_chinensis_fruits.jpg/640px-Litchi_chinensis_fruits.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/c/c4/OrangeTree.jpg/640px-OrangeTree.jpg",
    ],
    "coconut": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/45/Cocos_nucifera_coconut_palm.jpg/640px-Cocos_nucifera_coconut_palm.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b0/Rice_plants.jpg/640px-Rice_plants.jpg",
    ],
    "mango": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/90/Hapus_Mango.jpg/640px-Hapus_Mango.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/15/Red_Apple.jpg/640px-Red_Apple.jpg",
    ],
    "goji": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8e/Lycium_barbarum_fruit.jpg/640px-Lycium_barbarum_fruit.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Culinary_vegetables.jpg/640px-Culinary_vegetables.jpg",
    ],
    "melon": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/47/Melon_%28Cucumis_melo%29.jpg/640px-Melon_%28Cucumis_melo%29.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/6/6e/Grape_vineyard_in_Sicily.jpg/640px-Grape_vineyard_in_Sicily.jpg",
    ],
    "flower": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/40/Sunflower_sky_backdrop.jpg/640px-Sunflower_sky_backdrop.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2f/Culinary_vegetables.jpg/640px-Culinary_vegetables.jpg",
    ],
    "sorghum": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/7/7d/Sorghum_bicolor.jpg/640px-Sorghum_bicolor.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/99/Maize_field_in_Spring.jpg/640px-Maize_field_in_Spring.jpg",
    ],
    "beet": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/0/0e/Beetroots_in_a_basket.jpg/640px-Beetroots_in_a_basket.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4a/Potato_plants.jpg/640px-Potato_plants.jpg",
    ],
    "aquatic": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Fish_farming_in_Vietnam.jpg/640px-Fish_farming_in_Vietnam.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/2/2c/Aquaculture_in_China.jpg/640px-Aquaculture_in_China.jpg",
    ],
    "fish": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1e/Carp_in_a_pond.jpg/640px-Carp_in_a_pond.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Fish_farming_in_Vietnam.jpg/640px-Fish_farming_in_Vietnam.jpg",
    ],
    "shrimp": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/8/8a/Shrimp_farming.jpg/640px-Shrimp_farming.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Fish_farming_in_Vietnam.jpg/640px-Fish_farming_in_Vietnam.jpg",
    ],
    "crab": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/9/9a/Chinese_mitten_crab.jpg/640px-Chinese_mitten_crab.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4e/Fish_farming_in_Vietnam.jpg/640px-Fish_farming_in_Vietnam.jpg",
    ],
    "lotus": [
        "https://upload.wikimedia.org/wikipedia/commons/thumb/5/5a/Lotus_root.jpg/640px-Lotus_root.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/b/b0/Rice_plants.jpg/640px-Rice_plants.jpg",
    ],
}

CROP_URLS = {f"{key}.jpg": urls[0] for key, urls in CROP_IMAGE_SOURCES.items()}

# Pexels 图源（仅作服务端补下载备用；勿用于批量盲填，ID 与内容可能不符）
PEXELS_SOURCES = {}

# Pixabay 备用图源（Wikimedia 不可达时尝试）
PIXABAY_SOURCES = {
    "rice": "https://cdn.pixabay.com/photo/2016/11/29/09/16/rice-1868663_640.jpg",
    "wheat": "https://cdn.pixabay.com/photo/2013/07/13/01/47/wheat-155674_640.jpg",
    "corn": "https://cdn.pixabay.com/photo/2013/10/09/09/59/corn-192524_640.jpg",
    "soybean": "https://cdn.pixabay.com/photo/2016/03/27/22/42/field-1283863_640.jpg",
    "cotton": "https://cdn.pixabay.com/photo/2017/09/09/18/46/cotton-2727610_640.jpg",
    "rapeseed": "https://cdn.pixabay.com/photo/2016/05/27/18/32/rapeseed-1423668_640.jpg",
    "tea": "https://cdn.pixabay.com/photo/2016/11/29/08/41/tea-1869647_640.jpg",
    "citrus": "https://cdn.pixabay.com/photo/2016/03/05/19/02/orange-1239271_640.jpg",
    "peanut": "https://cdn.pixabay.com/photo/2016/11/29/03/53/peanut-1867825_640.jpg",
    "apple": "https://cdn.pixabay.com/photo/2016/11/29/04/54/apple-1868496_640.jpg",
    "potato": "https://cdn.pixabay.com/photo/2017/01/20/15/06/potatoes-1995776_640.jpg",
    "grape": "https://cdn.pixabay.com/photo/2013/07/12/17/47/grapes-152021_640.jpg",
    "sugarcane": "https://cdn.pixabay.com/photo/2016/11/29/09/38/sugar-cane-1868710_640.jpg",
    "vegetable": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "millet": "https://cdn.pixabay.com/photo/2016/11/29/09/16/rice-1868663_640.jpg",
    "barley": "https://cdn.pixabay.com/photo/2013/07/13/01/47/wheat-155674_640.jpg",
    "lychee": "https://cdn.pixabay.com/photo/2016/03/05/19/02/orange-1239271_640.jpg",
    "coconut": "https://cdn.pixabay.com/photo/2016/11/29/09/16/rice-1868663_640.jpg",
    "mango": "https://cdn.pixabay.com/photo/2016/11/29/04/54/apple-1868496_640.jpg",
    "goji": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "melon": "https://cdn.pixabay.com/photo/2013/07/12/17/47/grapes-152021_640.jpg",
    "flower": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "sorghum": "https://cdn.pixabay.com/photo/2013/07/13/01/47/wheat-155674_640.jpg",
    "beet": "https://cdn.pixabay.com/photo/2017/01/20/15/06/potatoes-1995776_640.jpg",
    "aquatic": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "fish": "https://cdn.pixabay.com/photo/2016/11/29/09/16/rice-1868663_640.jpg",
    "shrimp": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "crab": "https://cdn.pixabay.com/photo/2016/03/05/19/02/vegetables-1239272_640.jpg",
    "lotus": "https://cdn.pixabay.com/photo/2016/11/29/09/16/rice-1868663_640.jpg",
}

CROP_LABELS = {
    "rice": "水稻",
    "wheat": "小麦",
    "corn": "玉米",
    "soybean": "大豆",
    "cotton": "棉花",
    "rapeseed": "油菜",
    "tea": "茶叶",
    "citrus": "柑橘",
    "peanut": "花生",
    "apple": "苹果",
    "potato": "马铃薯",
    "grape": "葡萄",
    "sugarcane": "甘蔗",
    "vegetable": "蔬菜",
    "millet": "小米",
    "barley": "青稞",
    "lychee": "荔枝",
    "coconut": "椰子",
    "mango": "芒果",
    "goji": "枸杞",
    "melon": "哈密瓜",
    "flower": "花卉",
    "sorghum": "高粱",
    "beet": "甜菜",
    "aquatic": "水产",
    "fish": "淡水鱼",
    "shrimp": "对虾",
    "crab": "河蟹",
    "lotus": "莲藕",
}


def normalize_crop_key(key: str) -> str:
    key = (key or "vegetable").replace(".jpg", "").replace(".svg", "").strip().lower()
    return key if key in CROP_IMAGE_SOURCES else "vegetable"


def get_crop_image_sources(key: str) -> list[str]:
    crop_key = normalize_crop_key(key)
    urls = list(CROP_IMAGE_SOURCES.get(crop_key, CROP_IMAGE_SOURCES["vegetable"]))
    pix = PIXABAY_SOURCES.get(crop_key)
    if pix and pix not in urls:
        urls.append(pix)
    return urls


def get_crop_image_redirect(key: str, index: int = 0) -> str | None:
    sources = get_crop_image_sources(key)
    if 0 <= index < len(sources):
        return sources[index]
    return None


def _crop_scene_art(key: str) -> str:
    """各作物田间示意元素（SVG 片段）"""
    scenes = {
        "rice": """
  <rect x="0" y="210" width="640" height="150" fill="#1e8449"/>
  <rect x="0" y="230" width="640" height="35" fill="#2980b9" opacity="0.55"/>
  <rect x="60" y="250" width="520" height="25" fill="#3498db" opacity="0.45"/>
  <g fill="#f4d03f" stroke="#d4ac0d" stroke-width="1">
    <ellipse cx="120" cy="195" rx="6" ry="18"/><ellipse cx="140" cy="188" rx="6" ry="20"/>
    <ellipse cx="200" cy="192" rx="6" ry="19"/><ellipse cx="220" cy="185" rx="6" ry="21"/>
    <ellipse cx="400" cy="190" rx="6" ry="20"/><ellipse cx="420" cy="183" rx="6" ry="22"/>
    <ellipse cx="500" cy="188" rx="6" ry="19"/><ellipse cx="520" cy="181" rx="6" ry="21"/>
  </g>""",
        "wheat": """
  <rect x="0" y="210" width="640" height="150" fill="#7d6608"/>
  <g fill="#f1c40f" opacity="0.95">
    <ellipse cx="100" cy="200" rx="5" ry="16"/><ellipse cx="130" cy="195" rx="5" ry="17"/>
    <ellipse cx="250" cy="198" rx="5" ry="16"/><ellipse cx="280" cy="192" rx="5" ry="18"/>
    <ellipse cx="400" cy="200" rx="5" ry="17"/><ellipse cx="430" cy="194" rx="5" ry="16"/>
    <ellipse cx="540" cy="196" rx="5" ry="18"/><ellipse cx="570" cy="190" rx="5" ry="17"/>
  </g>""",
        "corn": """
  <rect x="0" y="210" width="640" height="150" fill="#196f3d"/>
  <g fill="#27ae60" stroke="#1e8449" stroke-width="2">
    <rect x="150" y="120" width="12" height="120" rx="3"/><rect x="320" y="110" width="12" height="130" rx="3"/>
    <rect x="480" y="125" width="12" height="115" rx="3"/>
  </g>
  <g fill="#f39c12">
    <ellipse cx="156" cy="115" rx="18" ry="28" transform="rotate(-15 156 115)"/>
    <ellipse cx="326" cy="105" rx="18" ry="30" transform="rotate(10 326 105)"/>
    <ellipse cx="486" cy="118" rx="18" ry="27" transform="rotate(-8 486 118)"/>
  </g>""",
        "cotton": """
  <rect x="0" y="210" width="640" height="150" fill="#239b56"/>
  <g fill="#aeb6bf" stroke="#ecf0f1" stroke-width="2">
    <circle cx="160" cy="170" r="22"/><circle cx="220" cy="155" r="20"/><circle cx="190" cy="190" r="18"/>
    <circle cx="380" cy="165" r="21"/><circle cx="440" cy="180" r="19"/><circle cx="410" cy="145" r="17"/>
    <circle cx="540" cy="175" r="20"/><circle cx="580" cy="160" r="18"/>
  </g>
  <g stroke="#6e2c00" stroke-width="3" fill="none">
    <line x1="160" y1="170" x2="160" y2="250"/><line x1="220" y1="155" x2="220" y2="250"/>
    <line x1="380" y1="165" x2="380" y2="250"/><line x1="440" y1="180" x2="440" y2="250"/>
    <line x1="540" y1="175" x2="540" y2="250"/>
  </g>""",
        "rapeseed": """
  <rect x="0" y="210" width="640" height="150" fill="#7d6608"/>
  <rect x="0" y="210" width="640" height="80" fill="#f4d03f" opacity="0.85"/>""",
        "soybean": """
  <rect x="0" y="210" width="640" height="150" fill="#1e8449"/>
  <g fill="#58d68d"><circle cx="180" cy="200" r="14"/><circle cx="320" cy="190" r="15"/><circle cx="460" cy="205" r="13"/></g>""",
    }
    return scenes.get(key, """
  <rect x="0" y="210" width="640" height="150" fill="#239b56"/>
  <g fill="#abebc6" opacity="0.8">
    <circle cx="200" cy="200" r="25"/><circle cx="350" cy="185" r="30"/><circle cx="500" cy="195" r="22"/>
  </g>""")


def _write_crop_svg(key: str, label: str) -> None:
    path = os.path.join(CROP_DIR, f"{key}.svg")
    gid = f"grad_{key}"
    scene = _crop_scene_art(key)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <defs>
    <linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#5dade2"/>
      <stop offset="45%" stop-color="#82e0aa"/>
      <stop offset="100%" stop-color="#1e8449"/>
    </linearGradient>
  </defs>
  <rect width="640" height="360" fill="url(#{gid})"/>
  <ellipse cx="540" cy="65" rx="48" ry="48" fill="#f9e79f"/>
  {scene}
  <rect x="0" y="268" width="640" height="92" fill="rgba(0,0,0,0.35)"/>
  <text x="320" y="310" text-anchor="middle" fill="#ffffff" font-size="36" font-family="Microsoft YaHei, SimHei, sans-serif" font-weight="700">{label}</text>
  <text x="320" y="342" text-anchor="middle" fill="#ecf0f1" font-size="16" font-family="Microsoft YaHei, SimHei, sans-serif">作物实景</text>
</svg>"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)


def ensure_crop_svgs(force: bool = False) -> None:
    os.makedirs(CROP_DIR, exist_ok=True)
    for key, label in CROP_LABELS.items():
        path = os.path.join(CROP_DIR, f"{key}.svg")
        if force or not os.path.exists(path):
            _write_crop_svg(key, label)


def _jpg_path(crop_key: str) -> str:
    return os.path.join(CROP_DIR, f"{normalize_crop_key(crop_key)}.jpg")


def has_valid_jpg(crop_key: str) -> bool:
    path = _jpg_path(crop_key)
    return os.path.exists(path) and os.path.getsize(path) > MIN_JPG_BYTES


def try_cache_remote_image(crop_key: str, url: str) -> bool:
    """尝试从单个 URL 下载并缓存 JPG。"""
    crop_key = normalize_crop_key(crop_key)
    path = _jpg_path(crop_key)
    headers = dict(DOWNLOAD_HEADERS)
    if "pixabay.com" in url:
        headers["Referer"] = "https://pixabay.com/"
    elif "pexels.com" in url:
        headers["Referer"] = "https://www.pexels.com/"
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                data = resp.read()
            if len(data) < MIN_JPG_BYTES:
                continue
            if data[:5].lower().startswith(b"<html") or data[:4] == b"<svg":
                continue
            with open(path, "wb") as fh:
                fh.write(data)
            return True
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError):
            if attempt == 0:
                time.sleep(0.4)
    return False


def download_crop_jpg(crop_key: str) -> bool:
    """按配置的多图源依次尝试下载某一作物的 JPG。"""
    crop_key = normalize_crop_key(crop_key)
    if has_valid_jpg(crop_key):
        return True
    for url in get_crop_image_sources(crop_key):
        if try_cache_remote_image(crop_key, url):
            return True
    return False


def download_all_crop_jpgs(max_workers: int = 4) -> tuple[int, int]:
    """并行下载全部作物 JPG，返回 (成功数, 失败数)。"""
    keys = list(CROP_LABELS.keys())
    ok = 0
    fail = 0
    workers = max(1, min(max_workers, len(keys)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(download_crop_jpg, key): key for key in keys}
        for future in as_completed(futures):
            key = futures[future]
            label = CROP_LABELS.get(key, key)
            try:
                if future.result():
                    ok += 1
                    print(f"  [作物图] 已缓存: {key}.jpg ({label})")
                else:
                    fail += 1
                    print(f"  [作物图] 未获取: {key}.jpg ({label})，将使用 SVG 兜底")
            except Exception as exc:
                fail += 1
                print(f"  [作物图] 下载异常 {key}.jpg: {exc}")
    return ok, fail


def resolve_crop_image_file(crop_key: str, try_remote: bool = False, source_index: int = 0) -> tuple[str, str] | None:
    """返回 (目录, 文件名) 供 send_from_directory 使用。"""
    crop_key = normalize_crop_key(crop_key)
    jpg_name = f"{crop_key}.jpg"
    svg_name = f"{crop_key}.svg"
    jpg_path = os.path.join(CROP_DIR, jpg_name)
    svg_path = os.path.join(CROP_DIR, svg_name)

    if os.path.exists(jpg_path) and os.path.getsize(jpg_path) > MIN_JPG_BYTES:
        return CROP_DIR, jpg_name

    if try_remote:
        if download_crop_jpg(crop_key):
            return CROP_DIR, jpg_name

    if os.path.exists(svg_path):
        return CROP_DIR, svg_name

    veg_svg = os.path.join(CROP_DIR, "vegetable.svg")
    if os.path.exists(veg_svg):
        return CROP_DIR, "vegetable.svg"
    return None


def count_valid_jpgs() -> tuple[int, int]:
    total = len(CROP_LABELS)
    cached = sum(1 for k in CROP_LABELS if has_valid_jpg(k))
    return cached, total


def ensure_crop_images(blocking: bool = True):
    """确保 SVG 兜底存在；尝试下载真实 JPG（blocking=False 时仅准备目录）。"""
    os.makedirs(CROP_DIR, exist_ok=True)
    ensure_crop_svgs(force=False)

    if os.environ.get("AGRI_SKIP_CROP_DOWNLOAD", "0") == "1":
        cached, total = count_valid_jpgs()
        print(f"[作物图] 已跳过联网下载（AGRI_SKIP_CROP_DOWNLOAD=1），本地 JPG: {cached}/{total}")
        return

    cached, total = count_valid_jpgs()
    missing = total - cached
    if missing <= 0:
        print(f"[作物图] 本地 JPG 已齐全（{cached}/{total}）")
        return

    workers = int(os.environ.get("AGRI_CROP_DOWNLOAD_WORKERS", "4"))
    print(f"[作物图] 正在下载真实作物照片（缺失 {missing} 张，并行 {workers}）...")
    ok, fail = download_all_crop_jpgs(max_workers=workers)
    print(f"[作物图] 下载完成：成功 {ok}，失败 {fail}（失败项使用 SVG 兜底）")


def start_crop_download_background() -> None:
    """后台线程下载，不阻塞 Web 服务启动。"""
    if os.environ.get("AGRI_SKIP_CROP_DOWNLOAD", "0") == "1":
        return
    cached, total = count_valid_jpgs()
    if cached >= total:
        return

    import threading

    def _worker():
        workers = int(os.environ.get("AGRI_CROP_DOWNLOAD_WORKERS", "4"))
        missing = total - cached
        print(f"[作物图] 后台下载已开始（缺失 {missing} 张）...")
        ok, fail = download_all_crop_jpgs(max_workers=workers)
        cached2, _ = count_valid_jpgs()
        print(f"[作物图] 后台下载完成：成功 {ok}，失败 {fail}；当前 JPG: {cached2}/{total}")

    threading.Thread(target=_worker, daemon=True).start()
