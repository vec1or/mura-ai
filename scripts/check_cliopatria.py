"""Проверка границ Cliopatria (Seshat, CC BY 4.0) против источников Mura по эпохам карты.

Для каждого года-эпохи: какие государства Cliopatria покрывают контрольные точки (Отрар, Туркестан, Тараз, Алматы,
Караганда, Атырау). Решение «показывать / не показывать» принимается вручную по этому отчёту.
Также сохраняет вырезку для Центральной Азии в data/raw_cache/cliopatria/ca.json (для build-скрипта).
Запуск: python scripts/check_cliopatria.py
"""
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_cache" / "cliopatria"
sys.stdout.reconfigure(encoding="utf-8")

BBOX = (44.0, 35.0, 90.0, 56.0)  # lon_min, lat_min, lon_max, lat_max — Казахстан и соседи
POINTS = {"Отрар": (68.30, 42.85), "Туркестан": (68.27, 43.30), "Тараз": (71.37, 42.90),
          "Алматы": (76.90, 43.24), "Караганда": (73.10, 49.80), "Атырау": (51.90, 47.10)}
YEARS = [-1500, -500, 650, 1000, 1400, 1650]


def rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def inside(pt, polys):
    x, y = pt
    for poly in polys:
        hit = False
        for k, ring in enumerate(poly):
            c = False
            n = len(ring)
            for i in range(n):
                x1, y1 = ring[i][:2]
                x2, y2 = ring[(i + 1) % n][:2]
                if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
                    c = not c
            if k == 0:
                hit = c
            elif c:  # точка в «дыре»
                hit = False
        if hit:
            return True
    return False


def bbox_of(polys):
    xs = [p[0] for poly in polys for p in poly[0]]
    ys = [p[1] for poly in polys for p in poly[0]]
    return min(xs), min(ys), max(xs), max(ys)


def load_ca():
    cache = RAW / "ca.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    with zipfile.ZipFile(RAW / "cliopatria.geojson.zip") as z:
        data = json.loads(z.read("cliopatria.geojson"))
    out = []
    for f in data["features"]:
        polys = rings(f["geometry"] or {"type": None})
        if not polys:
            continue
        x0, y0, x1, y1 = bbox_of(polys)
        if x1 < BBOX[0] or x0 > BBOX[2] or y1 < BBOX[1] or y0 > BBOX[3]:
            continue
        out.append(f)
    cache.write_text(json.dumps({"type": "FeatureCollection", "features": out}), encoding="utf-8")
    return {"features": out}


def main():
    feats = load_ca()["features"]
    print("признаки в рамке Центральной Азии:", len(feats))
    for year in YEARS:
        active = [f for f in feats if f["properties"]["FromYear"] <= year <= f["properties"]["ToYear"]]
        print(f"\n== {year}: государств в рамке — {len({f['properties']['Name'] for f in active})}")
        for name, pt in POINTS.items():
            hits = sorted({f["properties"]["Name"] for f in active if inside(pt, rings(f["geometry"]))})
            print(f"   {name:10s} → {', '.join(hits) or '—'}")


if __name__ == "__main__":
    main()
