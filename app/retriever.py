"""Смысловой поиск: multilingual-e5-small + FAISS."""
from __future__ import annotations

import re
from dataclasses import dataclass

import faiss
import numpy as np
import yaml

from app.config import EMBED_MODEL, FAISS_PATH, GLOSSARY_YAML, MIN_SCORE, TOP_K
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


_glossary: list[dict] | None = None


def _load_glossary() -> list[dict]:
    global _glossary
    if _glossary is None:
        path = GLOSSARY_YAML
        _glossary = yaml.safe_load(path.read_text(encoding="utf-8"))["terms"] if path.exists() else []
    return _glossary


def expand_query(query: str) -> str:
    """Переводы ключевых терминов вопроса на другие языки (по началу слова). Пустая строка, если терминов нет."""
    low = query.lower()
    words = re.findall(r"\w+", low)
    out: list[str] = []
    for term in _load_glossary():
        forms = [f for lang_forms in term.values() for f in lang_forms]
        hit = any((" " in f and f in low) or any(w.startswith(f) for w in words) for f in forms)
        if hit:
            for lang_forms in term.values():
                if lang_forms[0] not in out and lang_forms[0] not in low:
                    out.append(lang_forms[0])
    return " ".join(out)


@dataclass
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(self):
        self.chunks = read_chunks()
        self.index = faiss.read_index(str(FAISS_PATH))

    def search(self, query: str, lang: str | None = None, topic: str | None = None,
               k: int = TOP_K, min_score: float = MIN_SCORE, source_ids: set[str] | None = None) -> list[Hit]:
        """source_ids — искать только в этих источниках (например, вопрос о памятнике, выбранном на карте)."""
        # Двойной поиск: исходный вопрос + вопрос с переводами ключевых терминов (glossary.yaml).
        # Для каждого фрагмента берём лучшую оценку, поэтому расширение не ухудшает исходные совпадения.
        texts = [query]
        extra = expand_query(query)
        if extra:
            texts.append(f"{query} ({extra})")
        qv = embed(texts, "query")
        # с фильтром по теме/источнику ищем по всему индексу, иначе нужные фрагменты могут не попасть в первые 80
        n = len(self.chunks) if (topic or source_ids) else min(len(self.chunks), 80)
        scores, ids = self.index.search(qv, n)
        best: dict[int, float] = {}
        for row_s, row_i in zip(scores, ids, strict=True):
            for s, i in zip(row_s, row_i, strict=True):
                best[int(i)] = max(best.get(int(i), -1.0), float(s))
        cands = []
        for i, s in best.items():
            c = self.chunks[i]
            if (topic and topic not in c.topics) or (source_ids and c.source_id not in source_ids):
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
