"""Исторические границы для карты эпох: набор historical-basemaps (André Ourednik, GPL-3.0).
https://github.com/aourednik/historical-basemaps — границы приблизительные (так указывают сами авторы).

Скачивает 6 файлов, оставляет полигоны, пересекающие Центральную Азию, округляет координаты.
Запуск: python scripts/fetch_borders.py
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "static" / "borders"
BASE = "https://raw.githubusercontent.com/aourednik/historical-basemaps/master/geojson/"
# год эпохи на карте -> файл набора
# Используется только 1650 г.: для -1500, -500, 600, 1000, 1400 проверка по точкам (Отрар, Туркестан, Тараз,
# Караганда, Атырау) показала противоречия с научными источниками Mura AI (см. PROGRESS.md, итерация 15).
FILES = {1650: "world_1650"}
BBOX = (40.0, 33.0, 95.0, 58.0)  # lon_min, lat_min, lon_max, lat_max — Центральная Азия с соседями
sys.stdout.reconfigure(encoding="utf-8")


def coords(geom):
    t, c = geom["type"], geom["coordinates"]
    rings = c if t == "Polygon" else [r for p in c for r in p]
    for ring in rings:
        yield from ring


def intersects(geom) -> bool:
    xs, ys = zip(*[(p[0], p[1]) for p in coords(geom)], strict=True)
    return not (max(xs) < BBOX[0] or min(xs) > BBOX[2] or max(ys) < BBOX[1] or min(ys) > BBOX[3])


def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], list) else [round(c[0], 3), round(c[1], 3)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = {}
    for year, name in FILES.items():
        data = json.loads(urllib.request.urlopen(BASE + name + ".geojson", timeout=60).read())
        feats = []
        for f in data["features"]:
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon") or not intersects(g):
                continue
            props = f.get("properties") or {}
            feats.append({"type": "Feature", "properties": {"name": props.get("NAME") or props.get("SUBJECTO") or ""},
                          "geometry": {"type": g["type"], "coordinates": rnd(g["coordinates"])}})
        (OUT / f"{year}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False),
                                              encoding="utf-8")
        index[year] = name
        print(f"{name}: {len(feats)} polygons in Central Asia")
        time.sleep(1)
    (OUT / "SOURCE.txt").write_text(
        "historical-basemaps by André Ourednik, https://github.com/aourednik/historical-basemaps, GPL-3.0.\n"
        "Borders are approximate (per the dataset authors). Files: " + json.dumps(index) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
