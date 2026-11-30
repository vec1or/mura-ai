"""Периоды и координаты памятников для карты «машина времени».

Период берётся из карточки источника (поле meta.period), например:
  "1101 – 2000", "799 до н.э. – 400 н.э.", "-100 – 1800", "XII – начало ХХ в.", "100 BCE – 1800".
Если период не удаётся разобрать, памятник показывается на карте при любом положении ползунка.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.verify import _roman_to_int

_BCE = re.compile(r"до\s*н\.?\s*э|bce|bc\b|б\.?\s*з\.?\s*д|біздің заманымызға дейін", re.I)


def _year(part: str) -> int | None:
    part = part.strip()
    bce = bool(_BCE.search(part))
    m = re.search(r"-?\d{1,4}", part)
    if m:
        y = int(m.group())
        return -abs(y) if (bce or y < 0) else y
    # века римскими цифрами: «XII» -> 1101 (начало века) / конец века задаётся отдельно
    r = re.search(r"\b([IVXLCХІ]{1,6})\b", part)
    if r:
        c = _roman_to_int(r.group(1))
        if c:
            return -(c * 100) if bce else (c - 1) * 100 + 1
    return None


def parse_period(text: str | None) -> tuple[int, int] | None:
    """(начало, конец) в годах; до н.э. — отрицательные."""
    if not text:
        return None
    parts = re.split(r"\s+[–—-]\s+|\s*[–—]\s*", text.strip(), maxsplit=1)
    start = _year(parts[0])
    end = _year(parts[1]) if len(parts) > 1 else None
    if start is None:
        return None
    if end is None:
        end = start
    if start > end:  # «799 – 400 до н.э.»: признак «до н.э.» стоит только у второй части
        if _BCE.search(text) and start > 0:
            start = -start
        if start > end:
            start, end = end, start
    return start, end


def overlaps(period: tuple[int, int] | None, lo: int, hi: int) -> bool:
    return period is None or (period[0] <= hi and period[1] >= lo)


def fmt_year(y: int, lang: str) -> str:
    if y < 0:
        return {"ru": f"{-y} до н.э.", "kk": f"б.з.д. {-y}", "en": f"{-y} BCE"}[lang]
    return str(y)


@dataclass
class Place:
    source_id: str
    title: str
    lat: float
    lon: float
    period: tuple[int, int] | None
    period_text: str
    region: str
    type: str
    image: str
    tier: int


def places(sources: dict, lang: str) -> list[Place]:
    out = []
    for s in sources.values():
        m = s.meta or {}
        if m.get("lat") is None or m.get("lon") is None:
            continue
        out.append(Place(s.id, s.title_for(lang), float(m["lat"]), float(m["lon"]), parse_period(m.get("period")),
                         m.get("period", ""), (m.get("location") or "").split(",")[0], m.get("type", ""),
                         m.get("image", ""), s.tier))
    return out
