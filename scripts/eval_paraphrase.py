"""Устойчивость поиска к формулировкам (tests/eval_paraphrase.yaml): 45 запросов, отдельно tune и holdout.

Проверяется реальная выдача сайта — server.prepare (поиск, перевод фрагментов на язык вопроса, доказательства
спорных точек). Бесплатно: Claude не вызывается, поэтому ответы модели (в т.ч. отказ «нет в источниках») здесь
НЕ проверяются — только то, какие фрагменты модель получила бы.
Запуск: python scripts/eval_paraphrase.py [--verbose]
"""
import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import server  # noqa: E402


def group_ok(hits, g) -> bool:
    for h in hits:
        c = h.chunk
        if c.source_id not in g["sources"]:
            continue
        if g.get("legend"):
            if c.type == "legend":
                return True
        elif any(w.lower() in c.text.lower() for w in g["words"]):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    data = yaml.safe_load((ROOT / "tests" / "eval_paraphrase.yaml").read_text(encoding="utf-8"))["topics"]
    total = {"tune": [0, 0], "holdout": [0, 0]}
    fails = []
    for tid, t in data.items():
        print(f"\n== {t['title']}")
        for q in t["queries"]:
            lang, hits, _ = server.prepare(q["q"], q["lang"], "answer")
            if t.get("kind") == "none":
                top = max((h.score for h in hits), default=0)
                print(f"   ·  [{q['lang']}/{q['split']}] {len(hits)} фрагм., лучший {top:.3f}: "
                      f"{', '.join(sorted({h.chunk.source_id for h in hits}))[:90]}  — {q['q'][:50]}")
                continue
            res = [group_ok(hits, g) for g in q["need"]]
            ok = all(res)
            total[q["split"]][0] += ok
            total[q["split"]][1] += 1
            mark = "✓" if ok else "✗"
            detail = "" if ok else f"  (группы: {res})"
            print(f"   {mark} [{q['lang']}/{q['split']}] {q['q'][:70]}{detail}")
            if not ok:
                fails.append((tid, q))
                if args.verbose:
                    for h in hits:
                        print(f"        {h.chunk.source_id}/{h.chunk.lang} {h.score:.3f} {h.chunk.text[:90]!r}")
    for split, (ok, n) in total.items():
        print(f"\n{split}: {ok}/{n}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
