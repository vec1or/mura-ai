"""Импорт научных статей с открытой лицензией (CC BY) с CyberLeninka как источников уровня 2.

Берётся HTML-страница статьи (robots.txt её разрешает; PDF и просмотрщик запрещены и не используются),
текст — дословно, только основной текст: от первой фразы body_start до библиографии. Абзацы с ошибками
или испорченным распознаванием перечислены в exclude — исключаются, а не правятся.
Запуск: python scripts/import_cyberleninka.py
"""
import html
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sources"
sys.stdout.reconfigure(encoding="utf-8")

ARTICLES = {
    # Билялова Г. А. Некоторые аспекты истории образования казахского ханства // Народы и религии Евразии. 2018.
    # DOI 10.14258/nreur(2018)1-01. Лицензия CC BY (указана на странице статьи).
    # Аннотации (ru/en) не берём: в них Керей и Жанибек ошибочно названы «шибанидами» — основной текст
    # статьи верно называет их потомками Орда-Ежена.
    "sci_bilyalova_2018": {
        "slug": "nekotorye-aspekty-istorii-obrazovaniya-kazahskogo-hanstva",
        "lang": "ru",
        "body_start": "Образование Казахского ханства и становление казахской государственности",
        "body_end": "БИБЛИОГРАФИЧЕСКИЙ СПИСОК",
        "exclude": [".. .К,озыбас", "Сонан врлеп"],  # стихи Жамбыла, испорченные распознаванием текста
    },
}


def paragraphs(slug: str) -> list[str]:
    req = urllib.request.Request(f"https://cyberleninka.ru/article/n/{slug}", headers={"User-Agent": "MuraAI-edu/0.1"})
    page = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
    i = page.find('itemprop="articleBody"')
    j = page.find("</div>\n    </div>", i)
    ps = [html.unescape(re.sub(r"<[^>]+>", "", p)).replace("﻿", "").strip() for p in re.findall(r"<p>(.*?)</p>", page[i:j], re.S)]
    return [p for p in ps if p]


def main():
    for sid, a in ARTICLES.items():
        ps = paragraphs(a["slug"])
        start = next(k for k, p in enumerate(ps) if p.startswith(a["body_start"]))
        end = next(k for k, p in enumerate(ps) if p.startswith(a["body_end"]))
        body = [p for p in ps[start:end] if not any(p.startswith(x) for x in a["exclude"])]
        (OUT / f"{sid}.{a['lang']}.txt").write_text("\n".join(body) + "\n", encoding="utf-8")
        print(sid, a["lang"], len(body), "абзацев,", sum(map(len, body)), "символов")


if __name__ == "__main__":
    main()
