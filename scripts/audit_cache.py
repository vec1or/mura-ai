"""Аудит сохранённых ответов демо (после scripts/warm_cache.py --yes): бесплатно, без вызова Claude.

Для каждого вопроса демо: есть ли ответ, сколько ссылок, все ли даты/числа подтверждены цитатами,
есть ли честный отказ («нет в источниках»), помечено ли предание, если использован фрагмент-предание.
Запуск: python scripts/audit_cache.py
"""
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import server  # noqa: E402
from app.verify import check_answer, numbers  # noqa: E402

spec = importlib.util.spec_from_file_location("warm_cache", ROOT / "scripts" / "warm_cache.py")
wc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wc)

ABSTAIN = re.compile(r"нет (в|сведений)|не содерж|не найд|не говорится|жоқ|табылмады|not (in|found|contain)|do not (contain|mention)|don't", re.I)
LEGEND = re.compile(r"преда|легенд|аңыз|legend|tradition", re.I)


def main() -> int:
    rows, problems = [], 0
    for ui, mode, q in wc.demo_questions():
        lang, hits, key = server.prepare(q, ui, mode)
        ans = server.cache().get(key, lang, None) if hits else None
        if not hits:
            rows.append(("—", q, "нет фрагментов (отказ без вызова модели)"))
            continue
        if not ans:
            rows.append(("✗", q, "нет сохранённого ответа"))
            problems += 1
            continue
        checks = check_answer(ans.segments, ans.hits, numbers(q) if mode == "factcheck" else frozenset())
        bad = [c for c in checks if not c.ok]
        cites = sum(len(s.citations) for s in ans.segments)
        text = ans.text
        used_legend = any(ans.hits[i].chunk.type == "legend" for i in ans.used_hit_indices())
        notes = [f"ссылок {cites}"]
        if bad:
            notes.append("⚠ неподтверждённые числа: " + ", ".join(sorted({n for c in bad for n in c.unmatched})))
        if mode == "answer" and cites == 0:
            notes.append("отказ" if ABSTAIN.search(text) else "⚠ без ссылок и без отказа")
        if used_legend and not LEGEND.search(text):
            notes.append("⚠ предание без пометки")
        if ans.truncated:
            notes.append("⚠ обрезан")
        flag = "⚠" if any(n.startswith("⚠") for n in notes) else "✓"
        problems += flag == "⚠"
        rows.append((flag, q, "; ".join(notes)))
    for flag, q, note in rows:
        print(f"{flag} [{note}] {q[:70]}")
    print(f"\nВопросов: {len(rows)}, с замечаниями: {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
