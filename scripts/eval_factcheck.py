"""Проверка поиска в режиме «Проверить текст»: находит ли поиск по утверждениям источники,
опровергающие каждую намеренную ошибку (tests/eval_factcheck.yaml). Без вызова Claude — бесплатно.
Запуск: python scripts/eval_factcheck.py
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.retriever import Retriever, search_claims  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    data = yaml.safe_load((ROOT / "tests" / "eval_factcheck.yaml").read_text(encoding="utf-8"))["texts"]
    r = Retriever()
    found = total = 0
    for t in data:
        hits = search_claims(r, t["text"], t["lang"])
        got = {h.chunk.source_id for h in hits}
        print(f"== {t['id']} ({t['lang']}): {len(hits)} фрагм., источники: {', '.join(sorted(got))}")
        for e in t["errors"]:
            if not e["expect_sources"]:
                print(f"   —  {e['what']} (в базе нет — ожидается «нет в источниках»)")
                continue
            keys = [k.lower() for k in e.get("contains", [])]
            ok = any(h.chunk.source_id in e["expect_sources"] and (not keys or any(k in h.chunk.text.lower() for k in keys))
                     for h in hits)
            found += ok
            total += 1
            print(f"   {'✓' if ok else '✗'}  {e['what']}")
    print(f"\nОпровержение найдено: {found}/{total}")
    return 0 if found == total else 1


if __name__ == "__main__":
    sys.exit(main())
