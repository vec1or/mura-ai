"""Кэш ответов: сохранение, восстановление, сброс при изменении корпуса."""
from app.cache import AnswerCache, normalize
from app.corpus import Chunk
from app.llm import Answer, Citation, Segment
from app.retriever import Hit

CHUNKS = [Chunk(0, "s", "en", "", "Construction was halted in 1405.", "fact", ["turkestan"]),
          Chunk(1, "s", "en", "", "A blue bull destroyed the walls.", "legend", ["turkestan"])]


def answer():
    return Answer([Segment("Halted in 1405.", [Citation(0, "halted in 1405")])],
                  [Hit(CHUNKS[0], 0.9), Hit(CHUNKS[1], 0.8)], model="claude-opus-5-5")


def test_roundtrip(tmp_path):
    path = tmp_path / "answers.json"
    AnswerCache(CHUNKS, path).put("Why unfinished?", "en", None, answer())
    got = AnswerCache(CHUNKS, path).get("  why UNFINISHED ", "en", None)  # новый процесс, другой регистр
    assert got and got.cached and got.text == "Halted in 1405."
    assert got.used_hit_indices() == [0] and got.hits[1].chunk.type == "legend"


def test_key_depends_on_language_and_topic(tmp_path):
    c = AnswerCache(CHUNKS, tmp_path / "a.json")
    c.put("q", "en", None, answer())
    assert c.get("q", "ru", None) is None
    assert c.get("q", "en", "otrar") is None


def test_invalidated_when_corpus_changes(tmp_path):
    path = tmp_path / "a.json"
    AnswerCache(CHUNKS, path).put("q", "en", None, answer())
    changed = [Chunk(0, "s", "en", "", "Construction was halted in 1404.", "fact", ["turkestan"]), CHUNKS[1]]
    assert AnswerCache(changed, path).get("q", "en", None) is None


def test_errors_and_offline_not_cached(tmp_path):
    c = AnswerCache(CHUNKS, tmp_path / "a.json")
    c.put("q1", "en", None, Answer([], [Hit(CHUNKS[0], 0.9)], error="timeout"))
    c.put("q2", "en", None, Answer([], [Hit(CHUNKS[0], 0.9)], offline=True))
    assert c.get("q1", "en", None) is None and c.get("q2", "en", None) is None


def test_corrupted_file_is_ignored(tmp_path):
    path = tmp_path / "a.json"
    path.write_text("{not json", encoding="utf-8")
    c = AnswerCache(CHUNKS, path)
    assert c.get("q", "en", None) is None
    c.put("q", "en", None, answer())  # и перезаписывается корректно
    assert AnswerCache(CHUNKS, path).get("q", "en", None) is not None


def test_normalize():
    assert normalize("  Кто построил   мавзолей? ") == "кто построил мавзолей"


def test_survives_new_sources_and_shifted_ids(tmp_path):
    path = tmp_path / "a.json"
    AnswerCache(CHUNKS, path).put("q", "en", None, answer())
    # в начало базы добавлен новый источник: номера фрагментов сдвинулись, тексты ответа — те же
    grown = [Chunk(0, "new", "en", "", "Tamgaly petroglyphs.", "fact", ["x"])] + \
            [Chunk(c.id + 1, c.source_id, c.lang, c.section, c.text, c.type, c.topics) for c in CHUNKS]
    got = AnswerCache(grown, path).get("q", "en", None)
    assert got and got.text == "Halted in 1405." and got.hits[0].chunk.text == CHUNKS[0].text


def test_upgrade_old_format_entries(tmp_path):
    import json

    from app.cache import fingerprint
    path = tmp_path / "a.json"
    old = {"en|all|q": {"fp": fingerprint(CHUNKS), "hit_ids": [0, 1], "scores": [0.9, 0.8],
                        "segments": [{"text": "Halted in 1405.", "cites": [[0, "halted in 1405"]]}], "model": "m", "truncated": False}}
    path.write_text(json.dumps(old), encoding="utf-8")
    c = AnswerCache(CHUNKS, path)
    assert c.get("q", "en", None) is not None and c.upgrade() == 1
    shifted = [Chunk(9, "new", "en", "", "x", "fact", [])] + CHUNKS
    assert AnswerCache(shifted, path).get("q", "en", None) is not None


def test_migrate_prompt_keeps_clean_and_leaves_majority_stale(tmp_path):
    import json
    import re

    path = tmp_path / "a.json"
    c = AnswerCache(CHUNKS, path)
    c.put("clean", "en", None, answer())
    c.put("bad", "ru", None, Answer([Segment("По мнению большинства… большинство источников сходятся.", [])],
                                    [Hit(CHUNKS[0], 0.9)], model="m"))
    data = json.loads(path.read_text(encoding="utf-8"))
    for e in data.values():
        e["mfp"] = "old-mfp"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    c = AnswerCache(CHUNKS, path)
    assert c.get("clean", "en", None) is None  # до миграции обе записи устаревшие
    banned = re.compile(r"большинств\w* источник|most (of the )?sources|majority of (the )?sources|көпшілігі|дереккөздердің көп", re.I)
    assert c.migrate_prompt("old-mfp", banned) == (1, 1)

    c2 = AnswerCache(CHUNKS, path)
    assert c2.get("clean", "en", None) is not None
    assert c2.get("bad", "ru", None) is None and len(c2.data) == 2  # ничего не удалено
