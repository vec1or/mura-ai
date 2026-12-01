"""Границы государств для карты из Cliopatria (Seshat Global History Databank, CC BY 4.0).

Берутся только эпохи, где Cliopatria согласуется с источниками Mura (проверка — scripts/check_cliopatria.py):
650 (Западнотюркский каганат на юге), 1150 (Каракитаи на юге, кимако-кыпчаки в центре — источник о Туркестане:
«вассал Сельджукидов и Каракитаев»), 1400 (Тимуриды / Чагатайский улус / Золотая Орда), 1650 (Казахское ханство).
1000 не берётся: Cliopatria относит Отрар и Туркестан к Сельджукам, а наши источники — к Караханидам.
Саки (−500) не берутся: Cliopatria помещает в Жетысу юэчжей, наш источник — саков. Бронзовый век: государств нет.
Только государства (Type = POLITY, без союзов и колоний в скобках), только полигоны в рамке Центральной Азии,
контуры упрощены (Дуглас — Пекер), координаты округлены — чтобы файл был лёгким для браузера.
Запуск (после check_cliopatria.py): python scripts/build_borders_cliopatria.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check_cliopatria import BBOX, load_ca, rings  # noqa: E402

OUT = ROOT / "static" / "borders"
YEARS = [650, 1150, 1400, 1650]
TOL = 0.04  # градуса (~4 км): достаточно для масштаба страны
sys.stdout.reconfigure(encoding="utf-8")


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = (dx * dx + dy * dy) ** 0.5 or 1e-12
    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x2 * y1 - y2 * x1) / norm
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        return rdp(pts[: idx + 1], eps)[:-1] + rdp(pts[idx:], eps)
    return [pts[0], pts[-1]]


def in_bbox(poly):
    xs = [p[0] for p in poly[0]]
    ys = [p[1] for p in poly[0]]
    return not (max(xs) < BBOX[0] or min(xs) > BBOX[2] or max(ys) < BBOX[1] or min(ys) > BBOX[3])


def main():
    feats = load_ca()["features"]
    for year in YEARS:
        out = []
        for f in feats:
            p = f["properties"]
            if p.get("Type") != "POLITY" or p["Name"].startswith("(") or not (p["FromYear"] <= year <= p["ToYear"]):
                continue
            polys = []
            for poly in rings(f["geometry"]):
                if not in_bbox(poly):
                    continue
                new = []
                for ring in poly:
                    # замкнутый контур: начало = конец, поэтому упрощаем две половины отдельно
                    pts = [pt[:2] for pt in ring]
                    mid = len(pts) // 2
                    simp = rdp(pts[: mid + 1], TOL)[:-1] + rdp(pts[mid:], TOL)
                    r = [[round(x, 2), round(y, 2)] for x, y in simp]
                    if len(r) >= 4:
                        new.append(r)
                if new:
                    polys.append(new)
            if polys:
                out.append({"type": "Feature", "properties": {"name": p["Name"], "wiki": p.get("Wikipedia") or ""},
                            "geometry": {"type": "MultiPolygon", "coordinates": polys}})
        path = OUT / f"{year}.geojson"
        path.write_text(json.dumps({"type": "FeatureCollection", "features": out}, ensure_ascii=False, separators=(",", ":")),
                        encoding="utf-8")
        print(year, len(out), "государств,", path.stat().st_size // 1024, "КБ:", ", ".join(sorted(f["properties"]["name"] for f in out)))
    (OUT / "SOURCE.txt").write_text(
        "Cliopatria — Seshat Global History Databank, https://github.com/Seshat-Global-History-Databank/cliopatria\n"
        "Licence: CC BY 4.0. Paper: Scientific Data (2025), doi:10.1038/s41597-025-04516-9.\n"
        "Changes: only POLITY records for 650, 1150, 1400, 1650 CE; clipped to Central Asia; outlines simplified (RDP 0.04 deg).\n"
        "Borders are approximate (per the dataset authors). Eras not shown: Bronze Age (no polities in the dataset),\n"
        "1000 CE (dataset assigns Otrar/Turkestan to the Seljuks; Mura's sources: Karakhanids); Saka era (dataset: Yuezhi in Zhetysu;\n"
        "Mura's sources: Saka). The Silk Road era (900-1200) uses 1150 CE.\n", encoding="utf-8")


if __name__ == "__main__":
    main()
