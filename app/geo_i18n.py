"""Переводы метаданных памятников (регион, тип, названия в ареалах) на kk/ru/en.

Каталог Archaeology.kz отдаёт часть полей только по-русски; здесь — точные соответствия официальных названий
областей и типов памятников. Имена собственные в названиях не переводятся.
"""
from __future__ import annotations

import re

REGIONS = {
    "Акмолинская область": ("Ақмола облысы", "Akmola Region"),
    "Алматинская область": ("Алматы облысы", "Almaty Region"),
    "Атырауская область": ("Атырау облысы", "Atyrau Region"),
    "Ақтөбе облысы": ("Ақтөбе облысы", "Aktobe Region"),
    "Восточно-Казахстанская область": ("Шығыс Қазақстан облысы", "East Kazakhstan Region"),
    "Город Алматы": ("Алматы қаласы", "Almaty City"),
    "Город Астана": ("Астана қаласы", "Astana City"),
    "Жамбылская область": ("Жамбыл облысы", "Zhambyl Region"),
    "Жетысуская область": ("Жетісу облысы", "Zhetysu Region"),
    "Западно-Казахстанская область": ("Батыс Қазақстан облысы", "West Kazakhstan Region"),
    "Карагандинская область": ("Қарағанды облысы", "Karaganda Region"),
    "Костанайская Область": ("Қостанай облысы", "Kostanay Region"),
    "Кызылординская область": ("Қызылорда облысы", "Kyzylorda Region"),
    "Маңғыстау облысы": ("Маңғыстау облысы", "Mangystau Region"),
    "Павлодар облысы": ("Павлодар облысы", "Pavlodar Region"),
    "Северо-Казахстанская область": ("Солтүстік Қазақстан облысы", "North Kazakhstan Region"),
    "Түркістан облысы": ("Түркістан облысы", "Turkistan Region"),
    "Улытауская область": ("Ұлытау облысы", "Ulytau Region"),
    "город Шымкент": ("Шымкент қаласы", "Shymkent City"),
    "Нематериальное наследие ЮНЕСКО": ("ЮНЕСКО материалдық емес мұрасы", "UNESCO intangible heritage"),
}
REGION_RU = {"Түркістан облысы": "Туркестанская область", "Ақтөбе облысы": "Актюбинская область",
             "Маңғыстау облысы": "Мангистауская область", "Павлодар облысы": "Павлодарская область",
             "Костанайская Область": "Костанайская область"}

TYPES = {
    "Археологический ландшафт": ("Археологиялық ландшафт", "Archaeological landscape"),
    "Башня": ("Мұнара", "Tower"), "Город": ("Қала", "City"), "Городище": ("Қалашық", "Ancient settlement"),
    "Дом": ("Үй", "House"), "Исторический ландшафт": ("Тарихи ландшафт", "Historical landscape"),
    "Памятник архитектуры": ("Сәулет ескерткіші", "Architectural monument"), "Градостроительство": ("Қала құрылысы", "Urban planning"),
    "Комплекс": ("Кешен", "Complex"), "Мавзолей": ("Кесене", "Mausoleum"), "Колодец": ("Құдық", "Well"),
    "Мазар": ("Мазар", "Mazar"), "Медресе": ("Медресе", "Madrasa"), "Мечеть": ("Мешіт", "Mosque"),
    "Некрополь": ("Некрополь", "Necropolis"), "Нематериальное наследие": ("Материалдық емес мұра", "Intangible heritage"),
    "Памятник природы": ("Табиғат ескерткіші", "Natural monument"), "Петроглиф": ("Петроглиф", "Petroglyph"),
    "Поселение": ("Қоныс", "Settlement"), "Ритуальный комплекс": ("Ғұрыптық кешен", "Ritual complex"),
    "Серийный объект: маршруты Шёлкового пути": ("Сериялық нысан: Жібек жолы бағыттары", "Serial property: Silk Roads routes"),
    "Собор": ("Собор", "Cathedral"), "Соре тас": ("Сөре тас", "Sore tas (stone slab)"), "Стела": ("Стела", "Stele"),
    "Стоянка": ("Тұрақ", "Camp site"), "Храм": ("Ғибадатхана", "Temple"),
}

# «Могильник Байкара 3» → kk «Байкара 3 қорымы», en «Baikara 3 burial ground» (имя не переводим)
TITLE_TYPES = {
    "могильник": ("қорымы", "burial ground"), "курган": ("обасы", "kurgan"), "поселение": ("қонысы", "settlement"),
    "мавзолей": ("кесенесі", "mausoleum"), "некрополь": ("некрополі", "necropolis"), "городище": ("қалашығы", "ancient settlement"),
    "ограда": ("қоршауы", "enclosure"), "ограды": ("қоршаулары", "enclosures"), "стоянка": ("тұрағы", "camp site"),
    "комплекс": ("кешені", "complex"), "развалины": ("орны", "ruins"),
}


def region(ru: str, lang: str) -> str:
    if lang == "ru":
        return REGION_RU.get(ru, ru)
    pair = REGIONS.get(ru)
    return pair[0 if lang == "kk" else 1] if pair else ru


def mtype(ru: str, lang: str) -> str:
    if lang == "ru" or not ru:
        return ru
    return ", ".join((TYPES.get(p.strip(), (p.strip(), p.strip()))[0 if lang == "kk" else 1]) for p in ru.split(","))


def title(ru: str, lang: str) -> str:
    """Название из русской версии каталога → kk/en по типу памятника; если шаблон не узнан — без изменений."""
    if lang == "ru" or not ru:
        return ru
    i = 0 if lang == "kk" else 1
    m = re.match(r"^(\w+)\s+(.+)$", ru)  # «Могильник Байкара 3»
    name = None
    if m and m.group(1).lower() in TITLE_TYPES:
        name, kind = m.group(2), TITLE_TYPES[m.group(1).lower()][i]
    else:
        m = re.match(r"^(.+?),\s*(\w+)\.?$", ru)  # «Сыгнак, городище»
        if m and m.group(2).lower() in TITLE_TYPES:
            name, kind = m.group(1), TITLE_TYPES[m.group(2).lower()][i]
    if name is None:
        # описательное название («Ордабасы – символ единения народа») — в en оставляем только имя собственное
        return translit(re.split(r"\s[–-]\s|,", ru)[0].strip()) if lang == "en" else ru
    return f"{translit(name) if lang == 'en' else name} {kind}"


_LAT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүһі",
                ["a", "b", "v", "g", "d", "e", "yo", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
                 "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya", "a", "g", "q", "ng", "o", "u", "u", "h", "i"], strict=True))


def translit(s: str) -> str:
    """Кириллица → латиница для английского интерфейса (имена собственные)."""
    out = []
    for ch in s:
        low = ch.lower()
        if low in _LAT:
            lat = _LAT[low]
            out.append(lat.capitalize() if ch != low and lat else lat)
        else:
            out.append(ch)
    return "".join(out)
