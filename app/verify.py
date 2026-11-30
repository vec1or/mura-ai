"""Проверка ответа по цитатам (без LLM, детерминированно).

Для каждого фрагмента ответа проверяем:
  1. если в нём есть числа/даты/века — у него должна быть цитата;
  2. каждое число из фрагмента должно встречаться в его цитатах (или в тексте процитированных фрагментов источника).
Модель переводит цитату на язык пользователя, но числа при переводе не меняются, поэтому их можно сверить надёжно.
Римские века (XIV, ХІV) приводятся к арабским, чтобы «XIV в.» и «14th century» считались одним числом.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Кириллические буквы, похожие на латинские римские цифры (встречаются в казахских и русских текстах)
_CYR2LAT = str.maketrans({"Х": "X", "І": "I", "У": "V", "Ү": "V", "М": "M", "С": "C"})
_ROMAN_RE = re.compile(r"(?<![A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі])([IVXLCDMХІҮУ]{1,7})(?![A-Za-zА-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі])")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _roman_to_int(s: str) -> int | None:
    s = s.translate(_CYR2LAT)
    if not s or any(ch not in _ROMAN_VAL for ch in s):
        return None
    total, prev = 0, 0
    for ch in reversed(s):
        v = _ROMAN_VAL[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    # отсекаем местоимение «I» и случайные слова: века/годы в римской записи — от II до MM
    return total if 2 <= total <= 2100 and len(s) >= 2 else None


def numbers(text: str) -> set[str]:
    """Нормализованные числа: '38.7' и '38,7' совпадают; римские века переводятся в арабские."""
    out = {m.group().replace(",", ".") for m in _NUM_RE.finditer(text)}
    for m in _ROMAN_RE.finditer(text):
        v = _roman_to_int(m.group(1))
        if v is not None:
            out.add(str(v))
    # одиночные цифры (номера пунктов, «2 этапа») не несут исторического утверждения
    return {n for n in out if len(n.replace(".", "")) >= 2}


@dataclass
class SegmentCheck:
    has_facts: bool          # в фрагменте есть числа/даты/века
    cited: bool              # у фрагмента есть цитаты
    unmatched: set[str]      # числа, которых нет ни в цитате, ни в тексте источника

    @property
    def ok(self) -> bool:
        return not self.has_facts or (self.cited and not self.unmatched)


def check_segment(text: str, cited_texts: list[str], source_texts: list[str]) -> SegmentCheck:
    nums = numbers(text)
    if not nums:
        return SegmentCheck(False, bool(cited_texts), set())
    if not cited_texts:
        return SegmentCheck(True, False, nums)
    evidence = set().union(*(numbers(t) for t in cited_texts + source_texts))
    return SegmentCheck(True, True, nums - evidence)


def check_answer(segments, hits) -> list[SegmentCheck]:
    """segments: list[llm.Segment]; hits: list[retriever.Hit]."""
    checks = []
    for seg in segments:
        quotes = [c.cited_text for c in seg.citations]
        src_texts = [hits[c.hit_index].chunk.text for c in seg.citations]
        checks.append(check_segment(seg.text, quotes, src_texts))
    return checks
