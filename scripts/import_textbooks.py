"""Импорт школьных учебников «История Казахстана» (PDF с okulyk.kz, скачаны автором вручную).

Тексты используются по решению автора проекта с обязательным указанием авторов, издательства и года.
PDF и извлечённые тексты хранятся только локально (data/raw_textbooks/, data/sources/tb_*.txt — в .gitignore).

Каждая страница становится разделом «## с. N» — в карточке-доказательстве видно, на какой странице учебника цитата.
Запуск: python scripts/import_textbooks.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_textbooks"
OUT = ROOT / "data" / "sources"
REGISTRY = ROOT / "data" / "sources_textbooks.yaml"
sys.stdout.reconfigure(encoding="utf-8")

# Метаданные со страниц книг на okulyk.kz. Ключ — номер книги на сайте (имя PDF-файла).
BOOKS = {
    "1526": {"lang": "ru", "grade": 7, "year": 2025, "publisher": "Мектеп",
             "authors": "Омарбеков Т., Хабижанова Г., Картаева Т., Ногайбаева М., Абикенова Г.",
             "title": {"ru": "История Казахстана. Учебник для 7 класса", "kk": "Қазақстан тарихы. 7-сынып оқулығы (орыс тілінде)",
                       "en": "History of Kazakhstan. Grade 7 textbook (in Russian)"}},
    "1481": {"lang": "kk", "grade": 7, "year": 2025, "publisher": "Мектеп",
             "authors": "Омарбеков Т. және т.б.",
             "title": {"kk": "Қазақстан тарихы. 7-сынып оқулығы", "ru": "Қазақстан тарихы. Учебник для 7 класса (на казахском)",
                       "en": "History of Kazakhstan. Grade 7 textbook (in Kazakh)"}},
}
PAGE_WORD = {"ru": "с.", "kk": "б.", "en": "p."}


def clean(text: str) -> str:
    text = text.replace("­", "")                      # мягкие переносы
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)            # перенос слова по слогам
    text = re.sub(r"[ \t]+", " ", text)
    lines = [ln.strip() for ln in text.splitlines()]
    # склеиваем строки внутри абзаца; пустая строка или строка-заголовок — граница абзаца
    paras, cur = [], ""
    for ln in lines:
        if not ln:
            if cur:
                paras.append(cur)
                cur = ""
            continue
        cur = f"{cur} {ln}".strip() if cur else ln
        if ln.endswith((".", "!", "?", "»", ":")) and len(cur) > 300:
            paras.append(cur)
            cur = ""
    if cur:
        paras.append(cur)
    return "\n".join(p for p in paras if len(p) > 25)


def main() -> None:
    registry, report = [], []
    for pdf in sorted(RAW.glob("*.pdf")):
        book_id = re.sub(r"\D", "", pdf.stem) or pdf.stem
        meta = BOOKS.get(book_id)
        if not meta:
            report.append(f"{pdf.name}: нет метаданных в BOOKS — пропущен")
            continue
        reader = PdfReader(str(pdf))
        pages, chars = [], 0
        for n, page in enumerate(reader.pages, 1):
            txt = clean(page.extract_text() or "")
            chars += len(txt)
            if len(txt) > 120:
                pages.append(f"## {PAGE_WORD[meta['lang']]} {n}\n{txt}")
        sid = f"tb_{book_id}"
        lang = meta["lang"]
        (OUT / f"{sid}.{lang}.txt").write_text("\n".join(pages) + "\n", encoding="utf-8")
        report.append(f"{pdf.name}: {len(reader.pages)} стр., с текстом {len(pages)}, символов {chars}")
        if len(pages) < len(reader.pages) * 0.3:
            report.append("  ВНИМАНИЕ: мало текста — вероятно, PDF состоит из сканов; нужен OCR")
        registry.append({
            "id": sid, "ref": 300 + len(registry), "tier": 2, "collection": "textbook",
            "topics": ["textbook"], "author": f"{meta['authors']} — {meta['publisher']}, {meta['year']}",
            "title": meta["title"], "url": {lang: f"https://okulyk.kz/istorija-kazahstana/{book_id}/"},
            "license": f"Учебник ({meta['grade']} класс), изд. «{meta['publisher']}», {meta['year']}; используется с указанием авторов",
            "default_type": "fact",
            "legend_markers": ["легенд", "предани", "аңыз", "әпсана", "legend"],
            "meta": {"location": "Учебник", "period": "", "type": "Школьный учебник", "grade": meta["grade"]},
        })
    REGISTRY.write_text("# Сгенерировано scripts/import_textbooks.py — школьные учебники (тексты локально)\n"
                        + yaml.safe_dump({"sources": registry}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print("\n".join(report) or "нет PDF в data/raw_textbooks")


if __name__ == "__main__":
    main()
