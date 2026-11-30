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
