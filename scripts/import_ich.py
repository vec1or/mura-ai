"""Импорт описаний элементов нематериального культурного наследия ЮНЕСКО (Казахстан) из scripts/ich_unesco.json.

Тексты сняты со страниц ich.unesco.org (раздел Description) без изменений; добавлена только строка со списком
государств-заявителей для многонационального элемента «Соколиная охота». Запуск: python scripts/import_ich.py
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8")
items = json.loads((ROOT / "scripts" / "ich_unesco.json").read_text(encoding="utf-8"))
registry = []
for n, it in enumerate(items):
    (ROOT / "data" / "sources" / f"{it['id']}.en.txt").write_text(f"## {it['title']['en']}\n{it['text']}\n", encoding="utf-8")
    registry.append({
        "id": it["id"], "ref": 200 + n, "tier": 1, "collection": it["collection"], "topics": [it["collection"]],
        "author": "UNESCO Intangible Cultural Heritage", "title": it["title"], "url": {"en": it["u"]},
        "license": f"UNESCO, Representative List of the Intangible Cultural Heritage of Humanity (inscribed {it['year']})",
        "default_type": "fact", "legend_markers": [],
        "meta": {"location": "Нематериальное наследие ЮНЕСКО", "period": "", "type": "Нематериальное наследие",
                 "inscribed": it["year"]},
    })
(ROOT / "data" / "sources_unesco_ich.yaml").write_text(
    "# Сгенерировано scripts/import_ich.py — нематериальное культурное наследие ЮНЕСКО (элементы с участием Казахстана)\n"
    + yaml.safe_dump({"sources": registry}, allow_unicode=True, sort_keys=False), encoding="utf-8")
print(f"imported {len(registry)} ICH elements")
