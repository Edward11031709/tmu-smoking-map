#!/usr/bin/env python3
"""把各來源指定吸菸區資料整理成 data/smoking-areas.json。

收錄原則：只收「官方來源且有座標」或 OpenStreetMap 明確標記
smoking=designated / amenity=smoking_area 者；不猜座標。
新增縣市：在 data-src/ 放官方 CSV/JSON 後，在下方加一段轉換，
欄位統一為 name, lat, lng, address, type, hours, relative,
city, district, source, sourceUrl，再重跑本腳本。
"""
import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "data-src"
OUT = ROOT / "data" / "smoking-areas.json"

# 台灣合理座標範圍（含離島）
LAT_RANGE = (21.5, 26.5)
LNG_RANGE = (118.0, 122.5)

areas = []
sources = []
skipped = []


def add(area):
    try:
        lat, lng = float(area["lat"]), float(area["lng"])
    except (TypeError, ValueError):
        skipped.append((area.get("name"), "座標非數字"))
        return
    if not (LAT_RANGE[0] < lat < LAT_RANGE[1] and LNG_RANGE[0] < lng < LNG_RANGE[1]):
        skipped.append((area.get("name"), f"座標超出台灣範圍 {lat},{lng}"))
        return
    area["lat"], area["lng"] = round(lat, 6), round(lng, 6)
    areas.append(area)


# --- 臺北市：臺北市資料大平臺「臺北市指定吸菸區」CSV（衛生局） ---
taipei_csv = SRC / "taipei-smoking.csv"
if taipei_csv.exists():
    with open(taipei_csv, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            add({
                "name": r["地點"].strip(),
                "lat": r["緯度"], "lng": r["經度"],
                "address": r["地址"].strip(),
                "type": r["樣態"].strip(),
                "hours": r["開放時間"].strip(),
                "relative": r["相對位置"].strip(),
                "city": "臺北市",
                "district": r["行政區"].strip(),
                "source": "臺北市政府衛生局（臺北市資料大平臺）",
                "sourceUrl": "https://data.taipei/dataset/detail?id=8b2fcdeb-d14b-46c4-92d8-66ad07b96a91",
            })
    sources.append({
        "name": "臺北市政府衛生局「臺北市指定吸菸區」（臺北市資料大平臺）",
        "url": "https://data.taipei/dataset/detail?id=8b2fcdeb-d14b-46c4-92d8-66ad07b96a91",
        "note": "政府資料開放授權條款第 1 版；位置以現場公告及標示為準",
    })

# --- 其他縣市官方 JSON（data-src/<city>-smoking.json，欄位同統一格式） ---
for extra in sorted(SRC.glob("*-smoking.json")):
    if extra.name.startswith("osm-"):
        continue
    data = json.loads(extra.read_text(encoding="utf-8"))
    for a in data.get("areas", data if isinstance(data, list) else []):
        add(a)
    if isinstance(data, dict) and data.get("source"):
        sources.append(data["source"])

# --- OpenStreetMap 明確指定吸菸區（smoking=designated / amenity=smoking_area） ---
osm_file = SRC / "osm-smoking-designated.json"
if osm_file.exists():
    osm = json.loads(osm_file.read_text(encoding="utf-8"))
    import math
    def near_official(lat, lng):
        for a in areas:
            dlat, dlng = math.radians(lat - a["lat"]), math.radians(lng - a["lng"])
            h = math.sin(dlat/2)**2 + math.cos(math.radians(lat)) * math.cos(math.radians(a["lat"])) * math.sin(dlng/2)**2
            if 2 * 6371000 * math.asin(math.sqrt(h)) < 30:
                return True
        return False
    added = 0
    for el in osm.get("elements", []):
        tags = el.get("tags", {})
        lat = el.get("lat", (el.get("center") or {}).get("lat"))
        lng = el.get("lon", (el.get("center") or {}).get("lon"))
        if lat is None or lng is None:
            continue
        # 與已收錄官方點位重疊（30 公尺內）者不重複收錄，官方資料優先
        if near_official(lat, lng):
            continue
        # 明顯誤標排除（如「戒菸輔導區」非吸菸區）
        if "戒菸" in (tags.get("name") or ""):
            continue
        name = tags.get("name:zh") or tags.get("name") or "指定吸菸區（OpenStreetMap 標記）"
        addr = "".join(tags.get(k, "") for k in
                       ("addr:city", "addr:district", "addr:street", "addr:housenumber"))
        add({
            "name": name, "lat": lat, "lng": lng,
            "address": addr, "type": "指定吸菸區（OSM 社群標記，未經官方驗證）",
            "hours": tags.get("opening_hours", ""), "relative": "",
            "city": tags.get("addr:city", ""),
            "district": tags.get("addr:district", ""),
            "source": "OpenStreetMap",
            "sourceUrl": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
        })
        added += 1
    if added:
        sources.append({
            "name": "OpenStreetMap 指定吸菸區標記（amenity=smoking_area）",
            "url": "https://www.openstreetmap.org/copyright",
            "note": "社群貢獻、未經官方驗證，可能不完整或異動，以現場標示為準；© OpenStreetMap contributors",
        })

out = {
    "coverageNote": "台灣沒有全國統一的指定吸菸區開放資料。目前完整收錄臺北市官方資料，"
                    "其他縣市陸續補充中；未收錄不代表當地沒有指定吸菸區，請以現場標示與各縣市公告為準。",
    "sources": sources,
    "areas": areas,
}
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")),
               encoding="utf-8")
print(f"areas={len(areas)} skipped={len(skipped)} size={OUT.stat().st_size}B")
for name, why in skipped:
    print("SKIP", name, why)
