"""Кэш эмбеддингов: при пересборке считаются только новые/изменённые фрагменты."""
import numpy as np

from app import retriever
from app.corpus import Chunk


def test_rebuild_embeds_only_new_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(retriever, "FAISS_PATH", tmp_path / "chunks.faiss")
    monkeypatch.setattr(retriever, "EMB_CACHE", tmp_path / "emb_cache.npz")
    calls = []

    def fake_embed(texts, kind):
        calls.append(len(texts))
        return np.array([[float(len(t)), 1.0, 0.0] for t in texts], dtype="float32")

    monkeypatch.setattr(retriever, "embed", fake_embed)
    a = Chunk(0, "s", "ru", "", "первый фрагмент", "fact", ["x"])
    b = Chunk(1, "s", "ru", "", "второй фрагмент", "fact", ["x"])
    assert retriever.build_index([a, b]) == (0, 2)
    c = Chunk(2, "s", "ru", "", "новый фрагмент", "fact", ["x"])
    assert retriever.build_index([a, b, c]) == (2, 1)  # посчитан только новый
    assert calls == [2, 1]
    b2 = Chunk(1, "s", "ru", "", "второй фрагмент (исправлен)", "fact", ["x"])
    assert retriever.build_index([a, b2, c]) == (2, 1)  # изменённый текст пересчитывается
