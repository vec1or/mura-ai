"""Ареалы эпох по каталогу памятников Института археологии им. А.Х. Маргулана (Archaeology.kz).

Для каждой эпохи берутся памятники с координатами, чья датировка (из карточки каталога) пересекается с рамками
эпохи и не шире MAX_SPAN лет (иначе «3300 до н.э. – 1500 н.э.» попадал бы в любую эпоху).
Это не границы государств, а область, где археологи нашли памятники этого времени.
В файл попадают только метаданные (название, датировка, координаты, ссылка) — без текстов описаний.
Запуск (после scripts/fetch_archaeology.py details): python scripts/build_eras.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import geo_i18n  # noqa: E402
from app.geo import parse_period  # noqa: E402

DETAILS = ROOT / "data" / "raw_cache" / "details_ru.json"
CATALOG = ROOT / "data" / "raw_cache" / "catalog.json"
OUT = ROOT / "static" / "eras.json"
MAX_SPAN = 800
# год эпохи на карте -> (начало, конец) — общепринятые рамки периодов
ERAS = {-1500: (-2000, -1000), -500: (-800, -200), 650: (552, 744), 1000: (900, 1200), 1400: (1300, 1500), 1650: (1465, 1847)}
sys.stdout.reconfigure(encoding="utf-8")


def main():
    det = json.loads(DETAILS.read_text(encoding="utf-8"))
    slugs = json.loads(CATALOG.read_text(encoding="utf-8"))
    out = {"source": "Archaeology.kz — каталог памятников Института археологии им. А.Х. Маргулана", "eras": {}}
    for year, (a, b) in ERAS.items():
        pts = []
        for hid, v in det.items():
            per = parse_period(v.get("period"))
            if not per or v.get("lat") is None or per[1] - per[0] > MAX_SPAN or not (per[0] <= b and per[1] >= a):
                continue
            t = v.get("title", "")
            slug = f"{hid}-{slugs.get(hid, v.get('slug', ''))}"
            # [lat, lon, {kk, ru, en} название, [начало, конец] — форматируется в интерфейсе, id-slug для ссылки по языку]
            pts.append([round(v["lat"], 4), round(v["lon"], 4),
                        {lg: geo_i18n.title(t, lg) for lg in ("kk", "ru", "en")}, list(per), slug])
        out["eras"][str(year)] = {"range": [a, b], "points": pts}
        print(year, (a, b), len(pts))
    OUT.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
