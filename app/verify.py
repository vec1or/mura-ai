"""Проверка ответа по цитатам (без LLM, детерминированно).

Для каждого фрагмента ответа проверяем:
  1. если в нём есть числа/даты/века — у него должна быть цитата;
  2. каждое число из фрагмента должно встречаться в его цитатах (или в тексте процитированных фрагментов источника).
Итоговое предложение без своей цитаты («по данным большинства источников, битва была в 1727 году») считается
подтверждённым, только если все его числа есть в цитатах этого же ответа (не в остальной базе).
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


# Разделители тысяч: «80 000», «80,000», «80 000» (неразрывный/узкий пробел) → «80000».
# Группа — ровно 3 цифры, поэтому «38,7» (десятичная дробь) и «1727, 1728» (перечисление) не затрагиваются.
_THOUSANDS_RE = re.compile(r"(?<![\d.,])\d{1,3}(?:[    ,]\d{3})+(?![\d.,]\d)")


def numbers(text: str) -> set[str]:
    """Нормализованные числа: '38.7' и '38,7' совпадают; римские века переводятся в арабские."""
    text = _THOUSANDS_RE.sub(lambda m: re.sub(r"\D", "", m.group()), text)
    out = {m.group().replace(",", ".") for m in _NUM_RE.finditer(text)}
    for m in _ROMAN_RE.finditer(text):
        v = _roman_to_int(m.group(1))
        if v is not None:
            out.add(str(v))
    # одиночные цифры (номера пунктов, «2 этапа») не несут исторического утверждения
    return {n for n in out if len(n.replace(".", "")) >= 2}


# «14th century», «XIV в.», «XIV ғасыр», «late 14th – early 15th century»: числа в коротком окне перед словом «век»
_CENTURY_WORD = re.compile(r"centur|век|в\.|вв\.|ғасыр|ғ\.", re.I)
_ORDINAL = re.compile(r"(?<![\d.,])(\d{1,2})(?:st|nd|rd|th|-?го|-?й|-?ші|-?шы)?(?![\d.,])|(?<![A-Za-zА-Яа-яІі])([IVXLХІУҮ]{1,6})(?![A-Za-zА-Яа-яІі])")


def century_numbers(text: str) -> set[str]:
    """Числа, которые в тексте стоят как век (для сверки с годами доказательства)."""
    out = set()
    for m in _CENTURY_WORD.finditer(text):
        window = text[max(0, m.start() - 30):m.start()]
        for d, roman in _ORDINAL.findall(window):
            v = int(d) if d else _roman_to_int(roman)
            if v is not None and 1 <= v <= 21:
                out.add(str(v))
    return out


def centuries_of_years(texts: list[str]) -> set[str]:
    """Века, к которым относятся годы (3–4 цифры) в доказательствах: 1389 → 14, 1405 → 15."""
    out = set()
    for t in texts:
        for y in re.findall(r"(?<!\d)(\d{3,4})(?!\d)", t):
            if 100 <= int(y) <= 2100:
                out.add(str((int(y) - 1) // 100 + 1))
    return out


@dataclass
class SegmentCheck:
    has_facts: bool          # в фрагменте есть числа/даты/века
    cited: bool              # у фрагмента есть цитаты
    unmatched: set[str]      # числа, которых нет ни в цитате, ни в тексте источника
    summary: bool = False    # без своей цитаты, но все числа есть в цитатах этого же ответа

    @property
    def ok(self) -> bool:
        return not self.has_facts or ((self.cited or self.summary) and not self.unmatched)


def check_segment(text: str, cited_texts: list[str], source_texts: list[str]) -> SegmentCheck:
    nums = numbers(text)
    if not nums:
        return SegmentCheck(False, bool(cited_texts), set())
    if not cited_texts:
        return SegmentCheck(True, False, nums)
    evidence = set().union(*(numbers(t) for t in cited_texts + source_texts))
    left = nums - evidence
    # век, выведенный из года доказательства, — подтверждён (только если в тексте он стоит именно как век)
    left -= century_numbers(text) & centuries_of_years(cited_texts + source_texts)
    return SegmentCheck(True, True, left)


def check_answer(segments, hits, ignore: set[str] | frozenset = frozenset()) -> list[SegmentCheck]:
    """segments: list[llm.Segment]; hits: list[retriever.Hit]."""
    checks = []
    answer_quotes = [c.cited_text for seg in segments for c in seg.citations if c.cited_text]
    for seg in segments:
        quotes = [c.cited_text for c in seg.citations]
        src_texts = [hits[c.hit_index].chunk.text for c in seg.citations]
        chk = check_segment(seg.text, quotes, src_texts)
        if chk.has_facts and not chk.cited and answer_quotes:
            chk = summary_check(seg.text, answer_quotes)
        if ignore and chk.unmatched & ignore:
            # «Проверить текст»: число взято из проверяемого текста пользователя (его и опровергают)
            left = chk.unmatched - ignore
            chk = SegmentCheck(chk.has_facts, chk.cited, left, summary=chk.summary or (not chk.cited and not left))
        checks.append(chk)
    return checks


def summary_check(text: str, answer_quotes: list[str]) -> SegmentCheck:
    """Предложение без цитаты: сверяем его числа только с дословными цитатами этого ответа."""
    nums = numbers(text)
    evidence = set().union(*(numbers(q) for q in answer_quotes))
    left = nums - evidence - (century_numbers(text) & centuries_of_years(answer_quotes))
    return SegmentCheck(True, False, left, summary=not left)
