"""Сбор описаний памятников из каталога Archaeology.kz (Институт археологии им. А.Х. Маргулана).

Вежливый сбор: 1 запрос в секунду, robots.txt разрешает /heritages, страницы кэшируются в data/raw_cache/
(повторный запуск не скачивает заново). Текст сохраняется с указанием авторов и издания-источника.

  python scripts/fetch_archaeology.py catalog            # список памятников (83 страницы каталога, ru)
  python scripts/fetch_archaeology.py details            # карточки ru для всех памятников из каталога
  python scripts/fetch_archaeology.py select --top 60    # выбрать памятники с самыми подробными описаниями,
                                                         # скачать kk/en и записать в data/sources + реестр
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import bs4
import httpx2 as httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_cache"
OUT_SOURCES = ROOT / "data" / "sources"
REGISTRY = ROOT / "data" / "sources_archaeology.yaml"
CATALOG = RAW / "catalog.json"
DETAILS = RAW / "details_ru.json"
BASE = "https://archaeology.kz"
LANG_PREFIX = {"ru": "/ru", "en": "/en", "kk": ""}
REGION_CAP = 10
# приоритетные коллекции финала: Туркестан/Отрар, Сырдарья (Коркыт ата, Сыганак), Жетысу/Тараз (Шёлковый путь)
PRIORITY_CAPS = {"Түркістан облысы": 30, "Кызылординская область": 20, "Жамбылская область": 20, "Алматинская область": 12}
# ключевые события, о которых спрашивают на демо, — всегда в базе, вне лимитов по областям
# (48 — Аныракайская битва; 120 — мавзолей Жошы хана; 702 — Есим хана; 699 — Рабии Султан Бегим;
#  680 — подземная мечеть Бекет-ата; 298 — Ер Жанибек; 119 — Домбауыл; 732 — дом Абая)
MUST = ["48", "120", "702", "699", "680", "298", "119", "732"]
UA = "MuraAI-student-project/0.1 (educational, non-commercial; polite crawler 1 req/s)"

sys.stdout.reconfigure(encoding="utf-8")
_last = [0.0]


def get(url: str) -> str | None:
    """Скачать страницу с кэшем на диске и паузой ≥1 с между запросами."""
    RAW.mkdir(parents=True, exist_ok=True)
    fname = RAW / (re.sub(r"[^a-zA-Z0-9]+", "_", url.split("archaeology.kz", 1)[1]).strip("_") + ".html")
    if fname.exists():
        return fname.read_text(encoding="utf-8")
    wait = 1.0 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(3):
        try:
            r = httpx.get(url, headers={"User-Agent": UA}, timeout=30, follow_redirects=True)
            _last[0] = time.time()
            if r.status_code == 200:
                fname.write_text(r.text, encoding="utf-8")
                return r.text
            if r.status_code == 404:
                return None
        except httpx.HTTPError:
            pass
        time.sleep(2 * (attempt + 1))
    return None


def cmd_catalog():
    items = {}
    first = get(f"{BASE}/ru/heritages?page=1") or ""
    pages = max([int(x) for x in re.findall(r"heritages\?page=(\d+)", first)] or [1])
    for p in range(1, pages + 1):
        html = get(f"{BASE}/ru/heritages?page={p}") or ""
        for m in re.finditer(r"heritages/(\d+)-([a-z0-9-]+)", html):
            items[m.group(1)] = m.group(2)
        print(f"page {p}/{pages}: {len(items)} items", flush=True)
    CATALOG.write_text(json.dumps(items, ensure_ascii=False, indent=0), encoding="utf-8")


def parse(html: str) -> dict | None:
    s = bs4.BeautifulSoup(html, "html.parser")
    if not s.h1:
        return None
    info, desc = s.find(id="info"), s.find(id="description")
    if not desc:
        return None
    fields = {}
    if info:
        parts = [x.strip() for x in info.get_text("\n", strip=True).split("\n") if x.strip()]
        labels = {"Расположение": "location", "Период": "period", "Категория": "category", "Тип": "type", "Вид": "kind",
                  "Авторы": "authors", "Источники": "publication", "Location": "location", "Period": "period",
                  "Category": "category", "Type": "type", "Authors": "authors", "Sources": "publication",
                  "Орналасқан жері": "location", "Кезең": "period", "Санат": "category", "Түрі": "type",
                  "Авторлар": "authors", "Дереккөздер": "publication"}
        i = 0
        while i < len(parts) - 1:
            if parts[i] in labels:
                fields[labels[parts[i]]] = re.sub(r"\s+", " ", parts[i + 1])
                i += 2
            else:
                i += 1
    paras = [re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in desc.find_all(["p", "h2", "h3", "h4", "li"])]
    paras = [p for p in paras if p and p not in ("Описание", "Description", "Сипаттама")]
    text = "\n".join(dict.fromkeys(paras))  # без дублей, порядок сохраняется
    geo = {}
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            for obj in json.loads(m.group(1)):
                if isinstance(obj, dict) and obj.get("geo"):
                    geo = {"lat": obj["geo"]["latitude"], "lon": obj["geo"]["longitude"]}
                    if obj.get("image"):
                        geo["image"] = obj["image"][0]
        except (ValueError, KeyError, TypeError):
            pass
    fields.update(geo)
    return {"title": s.h1.get_text(" ", strip=True), "subtitle": (s.h1.find_next("p").get_text(" ", strip=True)
            if s.h1.find_next("p") else ""), "text": text, **fields}


def cmd_details():
    items = json.loads(CATALOG.read_text(encoding="utf-8"))
    out = json.loads(DETAILS.read_text(encoding="utf-8")) if DETAILS.exists() else {}
    for n, (hid, slug) in enumerate(items.items(), 1):
        if hid in out:
            continue
        html = get(f"{BASE}/ru/heritages/{hid}-{slug}")
        d = parse(html) if html else None
        out[hid] = d | {"slug": slug} if d else {"slug": slug, "text": ""}
        if n % 25 == 0:
            DETAILS.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            print(f"{n}/{len(items)}", flush=True)
    DETAILS.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print("done", len(out))


def region_of(d: dict) -> str:
    return (d.get("location") or d.get("subtitle") or "").split(",")[0].strip()


def cmd_select(top: int, min_chars: int):
    det = json.loads(DETAILS.read_text(encoding="utf-8"))
    # только с координатами (для карты) и достаточно подробным описанием; не больше per_region на область,
    # чтобы база покрывала всю страну, а не одну область
    # памятники, уже внесённые вручную в data/sources.yaml (та же статья каталога), не дублируем
    manual = yaml.safe_load((ROOT / "data" / "sources.yaml").read_text(encoding="utf-8"))["sources"]
    known = {m.group(1) for src in manual for u in src.get("url", {}).values()
             for m in [re.search(r"archaeology\.kz/(?:\w\w/)?heritages/(\d+)-", u)] if m}
    cands = [(hid, d) for hid, d in det.items()
             if len(d.get("text", "")) >= min_chars and d.get("lat") and hid not in known]
    cands.sort(key=lambda x: -len(x[1]["text"]))
    per_region: dict[str, int] = {}
    chosen = []
    for hid, d in cands:
        r = region_of(d)
        if per_region.get(r, 0) >= PRIORITY_CAPS.get(r, REGION_CAP):
            continue
        per_region[r] = per_region.get(r, 0) + 1
        chosen.append((hid, d))
        if len(chosen) >= top:
            break
    # обязательные — в конце списка, чтобы номера ref остальных источников не сдвигались
    chosen += [(hid, det[hid]) for hid in MUST if hid in det and hid not in {h for h, _ in chosen} and hid not in known]
    registry = []
    for hid, d in chosen:
        sid = f"arch_{hid}"
        titles, urls = {}, {}
        for lang in ("ru", "kk", "en"):
            url = f"{BASE}{LANG_PREFIX[lang]}/heritages/{hid}-{d['slug']}"
            dd = d if lang == "ru" else parse(get(url) or "")
            if not dd or len(dd.get("text", "")) < 200:
                continue
            titles[lang], urls[lang] = dd["title"], url
            (OUT_SOURCES / f"{sid}.{lang}.txt").write_text(f"## {dd['title']}\n{dd['text']}\n", encoding="utf-8")
        if "ru" not in titles:
            continue
        authors = d.get("authors", "").replace("  ", " ")
        registry.append({
            "id": sid, "ref": 100 + len(registry), "topics": [region_of(d) or "Казахстан"],
            "author": f"{authors}, Archaeology.kz" if authors else "Archaeology.kz",
            "title": titles, "url": urls,
            "license": "Институт археологии им. А.Х. Маргулана, Archaeology.kz" + (f"; изд.: {d['publication'][:160]}" if d.get("publication") else ""),
            "default_type": "fact",
            "legend_markers": ["легенд", "предани", "аңыз", "әпсана", "legend"],
            "meta": {k: d.get(k, "") for k in ("location", "period", "category", "type", "kind", "lat", "lon", "image")},
        })
        print(f"{sid}: {d['title'][:50]} | {region_of(d)} | langs={list(titles)}", flush=True)
    REGISTRY.write_text("# Сгенерировано scripts/fetch_archaeology.py — памятники из каталога Archaeology.kz\n"
                        + yaml.safe_dump({"sources": registry}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"selected {len(registry)} monuments -> {REGISTRY.name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["catalog", "details", "select"])
    ap.add_argument("--top", type=int, default=150)
    ap.add_argument("--min-chars", type=int, default=600)
    a = ap.parse_args()
    {"catalog": cmd_catalog, "details": cmd_details}.get(a.cmd, lambda: cmd_select(a.top, a.min_chars))()
