"""Смысловой поиск: multilingual-e5-small + FAISS."""
from __future__ import annotations

from dataclasses import dataclass

import faiss
import numpy as np

from app.config import EMBED_MODEL, FAISS_PATH, MIN_SCORE, TOP_K
from app.corpus import Chunk, read_chunks

_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        try:  # сначала из локального кэша: быстрее и работает без интернета
            _model = SentenceTransformer(EMBED_MODEL, device="cpu", local_files_only=True)
        except Exception:
            _model = SentenceTransformer(EMBED_MODEL, device="cpu")
    return _model


def embed(texts: list[str], kind: str) -> np.ndarray:
    # e5 требует префиксы "query: " / "passage: "
    vecs = get_model().encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True, batch_size=32)
    return np.asarray(vecs, dtype="float32")


def build_index(chunks: list[Chunk]) -> None:
    vecs = embed([f"{c.section}\n{c.text}" if c.section else c.text for c in chunks], "passage")
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)
    FAISS_PATH.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(FAISS_PATH))


@dataclass
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(self):
        self.chunks = read_chunks()
        self.index = faiss.read_index(str(FAISS_PATH))

    def search(self, query: str, lang: str | None = None, topic: str | None = None,
               k: int = TOP_K, min_score: float = MIN_SCORE) -> list[Hit]:
        q = embed([query], "query")
        scores, ids = self.index.search(q, min(len(self.chunks), 40))
        cands = []
        for s, i in zip(scores[0], ids[0], strict=True):
            c = self.chunks[int(i)]
            if topic and topic not in c.topics:
                continue
            # межъязыковое сходство у e5 систематически ниже, поэтому для фрагментов на другом языке порог мягче
            thr = min_score if (lang is None or c.lang == lang) else min_score - 0.02
            if float(s) >= thr:
                cands.append(Hit(c, float(s)))
        cands.sort(key=lambda h: -h.score)
        # Межъязыковое покрытие: часть источников есть не на всех языках (например, UNESCO — только en/ru),
        # а сходство между языками у e5 ниже. Поэтому берём лучшие фрагменты в целом
        # и гарантируем по 2 лучших фрагмента на каждом языке; модель переводит ответ сама.
        picked: list[Hit] = []
        for h in cands[: max(1, k // 2)]:
            picked.append(h)
        for lg in ("kk", "ru", "en"):
            for h in [h for h in cands if h.chunk.lang == lg][:3]:
                if h not in picked:
                    picked.append(h)
        for h in cands:
            if len(picked) >= k + 3:
                break
            if h not in picked:
                picked.append(h)
        picked = picked[: k + 3]
        picked.sort(key=lambda h: -h.score)
        return picked
