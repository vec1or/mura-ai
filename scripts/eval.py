"""Проверка качества на 30 запросах (tests/eval_queries.yaml).

  python scripts/eval.py --retrieval   # только поиск, без API (бесплатно)
  python scripts/eval.py               # поиск + ответы Claude (нужен ANTHROPIC_API_KEY, ~30 запросов к API)

Результаты: eval_results/report.md и eval_results/results.csv. Смысл ответов и перевод проверяет автор вручную.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

import yaml  # noqa: E402

from app import config  # noqa: E402
from app.corpus import load_sources  # noqa: E402
from app.llm import generate  # noqa: E402
from app.retriever import Retriever  # noqa: E402
from app.verify import check_answer  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--retrieval", action="store_true", help="проверить только поиск, без вызова LLM")
args = ap.parse_args()

queries = yaml.safe_load((config.ROOT / "tests" / "eval_queries.yaml").read_text(encoding="utf-8"))["queries"]
retriever, sources = Retriever(), load_sources()
out_dir = config.ROOT / "eval_results"
out_dir.mkdir(exist_ok=True)

rows = []
for i, q in enumerate(queries, 1):
    hits = retriever.search(q["q"], lang=q["lang"])
    found = {h.chunk.source_id for h in hits}
    if q["kind"] == "none":
        retr_ok = None  # для «нет ответа» важен итоговый ответ модели
    else:
        retr_ok = bool(found & set(q["expect_sources"]))
    row = {"#": i, "lang": q["lang"], "kind": q["kind"], "question": q["q"],
           "top_score": f"{hits[0].score:.3f}" if hits else "-", "found_sources": ",".join(sorted(found)),
           "retrieval_ok": retr_ok, "answer": "", "citations": "", "facts_verified": "", "answer_ok": None}
    if not args.retrieval:
        ans = generate(q["q"], hits, sources, q["lang"])
        text = ans.text
        row["answer"] = text if not ans.error else f"ERROR {ans.error}"
        row["citations"] = len(ans.used_hit_indices())
        checks = check_answer(ans.segments, hits)
        # фрагменты с датами/числами, подтверждённые цитатой с теми же числами
        row["facts_verified"] = f"{sum(c.ok for c in checks if c.has_facts)}/{sum(c.has_facts for c in checks)}"
        if q["kind"] == "none":
            # ожидаем отсутствие цитат (модель сообщает, что в базе нет сведений) или пустой поиск
            row["answer_ok"] = (not hits) or row["citations"] == 0
        else:
            low = text.lower()
            row["answer_ok"] = row["citations"] > 0 and any(k.lower() in low for k in q["expect_any"])
    rows.append(row)
    print(f"{i:2d} [{q['lang']}/{q['kind']}] retr={row['retrieval_ok']} ans={row['answer_ok']} top={row['top_score']} {q['q'][:60]}")

with open(out_dir / "results.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)


def rate(key, kinds):
    vals = [r[key] for r in rows if r["kind"] in kinds and r[key] is not None]
    return f"{sum(vals)}/{len(vals)}" if vals else "—"


lines = ["# Mura AI — результаты проверки на 30 запросах", "",
         f"Модель: `{config.LLM_MODEL}` (effort `{config.LLM_EFFORT}`)" if not args.retrieval else "Режим: только поиск",
         "", "| Язык | Поиск: нужный источник найден | Ответ: верный и с цитатой | «Нет в базе» распознано |", "|---|---|---|---|"]
for lang in config.LANGS:
    sub = [r for r in rows if r["lang"] == lang]
    ret = [r["retrieval_ok"] for r in sub if r["retrieval_ok"] is not None]
    ans = [r["answer_ok"] for r in sub if r["kind"] != "none" and r["answer_ok"] is not None]
    non = [r["answer_ok"] for r in sub if r["kind"] == "none" and r["answer_ok"] is not None]
    lines.append(f"| {lang} | {sum(ret)}/{len(ret)} | {sum(ans)}/{len(ans) if ans else '—'} | {sum(non)}/{len(non) if non else '—'} |")
fv = [tuple(map(int, r["facts_verified"].split("/"))) for r in rows if r["facts_verified"]]
if fv:
    lines += ["", f"Даты и числа, подтверждённые цитатами (app/verify.py): {sum(a for a, _ in fv)}/{sum(b for _, b in fv)}"]
lines += ["", f"Итого поиск: {rate('retrieval_ok', ['fact', 'legend'])}; ответы: {rate('answer_ok', ['fact', 'legend'])}; "
          f"«нет в базе»: {rate('answer_ok', ['none'])}", "", "## Ответы", ""]
for r in rows:
    lines.append(f"**{r['#']}. [{r['lang']}/{r['kind']}] {r['question']}**  ")
    lines.append(f"поиск: {r['found_sources'] or '—'} (top {r['top_score']})  ")
    if r["answer"]:
        lines.append(f"> {r['answer'].strip().replace(chr(10), ' ')}")
    lines.append("")
(out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines[:12]))
