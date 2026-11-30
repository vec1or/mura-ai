"""Язык вопроса: ответ даётся на языке, на котором спросили, а не на языке интерфейса."""
from __future__ import annotations

import re

_KK = re.compile(r"[әғқңөұүһіӘҒҚҢӨҰҮҺІ]")
_CYR = re.compile(r"[А-Яа-яЁё]")
_LAT = re.compile(r"[A-Za-z]")


def detect_lang(text: str, default: str = "ru") -> str:
    """kk — есть казахские буквы; ru — кириллица; en — латиница. Слишком короткий/смешанный текст — язык интерфейса."""
    if _KK.search(text):
        return "kk"
    cyr, lat = len(_CYR.findall(text)), len(_LAT.findall(text))
    if cyr + lat < 3:
        return default
    if cyr > 2 * lat:
        return "ru" if default != "kk" else "kk"  # казахский вопрос без особых букв не переключаем на русский
    if lat > 2 * cyr:
        return "en"
    return default
