"""Прогрев кэша ответов перед демо: вопросы сценария отвечают мгновенно и без интернета («⚡ Сохранённый ответ»).

Вопросы берутся из DEMO.md (таблица вопросов и реплики «…?» сценария), коллекций главного экрана
и примера текста для «Проверить текст» — ничего не нужно поддерживать дважды.

    python scripts/warm_cache.py          # только показать, каких ответов нет и сколько примерно токенов (бесплатно)
    python scripts/warm_cache.py --yes    # получить недостающие ответы через Claude (платно) и сохранить в кэш

Ключ кэша и поиск — те же, что у сервера (app.server.prepare). После прогрева перезапустите сервер,
чтобы он перечитал кэш.
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from app import config, server  # noqa: E402
from app.lang import detect_lang  # noqa: E402
from app.llm import generate  # noqa: E402

PROMPT_TOKENS = 1200  # системный промпт + обёртка документов, оценка сверху
ANSWER_TOKENS = 450   # ответ ~120 слов с цитатами
# Цены Claude Opus 5.5 (Anthropic API, $ за 1 млн токенов, справочник claude-api на 11.2026); у другой модели — свои
PRICE_IN, PRICE_OUT = 4.0, 20.0


def demo_questions() -> list[tuple[str, str, str]]:
    """[(язык интерфейса, режим, текст)] без повторов."""
    out: list[tuple[str, str, str]] = []
    md = (ROOT / "DEMO.md").read_text(encoding="utf-8")
    for lg, q in re.findall(r"^\|\s*(kk|ru|en)\s*\|\s*([^|]+?)\s*\|", md, flags=re.M):
        out.append((lg, "answer", q))
    # реплики «…?» только из строк сценария с таймкодом (| 0:40–2:00 | …), не из ответов жюри
    for line in re.findall(r"^\|\s*\d+:\d\d.*$", md, flags=re.M):
        for q in re.findall(r"«([^«»]{8,160}\?)»", line):
            if q != "Миф или факт?":
                out.append((detect_lang(q, "ru"), "answer", q))
    for c in yaml.safe_load((config.DATA_DIR / "collections.yaml").read_text(encoding="utf-8"))["collections"]:
        for lg, qs in c["questions"].items():
            out.extend((lg, "answer", q) for q in qs)
    i18n = (ROOT / "static" / "i18n.js").read_text(encoding="utf-8")
    # пресеты «Проверить текст»: ответ ChatGPT, конспект к ЕНТ, пост из соцсетей
    for key in ("example_check", "example_exam", "example_post"):
        block = re.search(key + r":\s*\{(.*?)\n\s*\},", i18n, flags=re.S)
        if block:
            for lg, text in re.findall(r'(kk|ru|en):\s*"((?:[^"\\]|\\.)*)"', block.group(1)):
                out.append((lg, "factcheck", text))
    seen, uniq = set(), []
    for item in out:
        if item not in seen:
            seen.add(item)
            uniq.append(item)
    return uniq


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="получить недостающие ответы через Claude (платно)")
    args = ap.parse_args()
    items = demo_questions()
    missing, tokens_in = [], 0
    print(f"Вопросов демо: {len(items)}")
    for ui, mode, q in items:
        lang, hits, key = server.prepare(q, ui, mode)
        if not hits:
            status = "нет в базе (кэш не нужен)"
        elif (c := server.cache().get(key, lang, None)) and [h.chunk.id for h in c.hits] == [h.chunk.id for h in hits]:
            status = "✓ в кэше"
        else:
            status = "— нет ответа"
            missing.append((q, lang, mode, hits, key))
            tokens_in += PROMPT_TOKENS + sum(len(h.chunk.text) for h in hits) // 3
        print(f"  [{lang}/{mode}] {status}: {q[:70]}")
    print(f"\nНе хватает ответов: {len(missing)}; оценка ≈ {tokens_in:,} входных и ≈ {len(missing) * ANSWER_TOKENS:,} "
          f"выходных токенов (модель {config.LLM_MODEL}).")
    if config.LLM_MODEL == "claude-opus-5-5":
        usd = tokens_in / 1e6 * PRICE_IN + len(missing) * ANSWER_TOKENS / 1e6 * PRICE_OUT
        print(f"Примерная стоимость: ${usd:.2f} (+ токены размышления модели, обычно до ~30% сверху).")
    if not missing:
        return 0
    if not args.yes:
        print("Ничего не потрачено. Чтобы получить ответы, запустите с --yes.")
        return 0
    if not config.has_api_key():
        print("Нет ANTHROPIC_API_KEY — прогрев невозможен.")
        return 1
    ok = 0
    for q, lang, mode, hits, key in missing:
        ans = generate(q, hits, server.sources(), lang, mode=mode)
        if ans.error or not ans.segments:
            print(f"  ✗ {q[:60]} — {ans.error or 'пустой ответ'}")
            continue
        server.cache().put(key, lang, None, ans)
        ok += 1
        print(f"  ✓ {q[:60]}")
    print(f"\nСохранено ответов: {ok}/{len(missing)}. Перезапустите сервер, чтобы он перечитал кэш.")
    return 0 if ok == len(missing) else 1


if __name__ == "__main__":
    sys.exit(main())
