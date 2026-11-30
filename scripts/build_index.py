"""Сборка базы: источники → фрагменты → SQLite → эмбеддинги e5 → FAISS.
Запуск: python scripts/build_index.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app.config import DB_PATH, FAISS_PATH  # noqa: E402
from app.corpus import build_chunks, write_db  # noqa: E402
from app.retriever import build_index  # noqa: E402

chunks = build_chunks()
write_db(chunks)
print(f"Фрагментов: {len(chunks)}")
for key, name in [(lambda c: c.source_id, "по источникам"), (lambda c: c.lang, "по языкам"), (lambda c: c.type, "по типу")]:
    print(f"  {name}: {dict(Counter(map(key, chunks)))}")
print("Строю эмбеддинги…")
cached, computed = build_index(chunks)
print(f"  эмбеддинги: из кэша {cached}, посчитано заново {computed}")
print(f"Готово: {DB_PATH.name}, {FAISS_PATH.name}")
