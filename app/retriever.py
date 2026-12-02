"""Смысловой поиск: multilingual-e5-small + FAISS."""
from __future__ import annotations

import hashlib
import math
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


EMB_CACHE = FAISS_PATH.parent / "emb_cache.npz"


def _passage(c: Chunk) -> str:
    return f"{c.section}\n{c.text}" if c.section else c.text


def build_index(chunks: list[Chunk]) -> tuple[int, int]:
    """Строит FAISS-индекс. Эмбеддинги неизменных фрагментов берутся из кэша (ключ — sha1 модели и текста),
    поэтому пересборка после добавления источников считает только новые фрагменты. Возвращает (из кэша, посчитано)."""
    keys = [hashlib.sha1(f"{EMBED_MODEL}|{_passage(c)}".encode()).hexdigest() for c in chunks]
    cache: dict[str, np.ndarray] = {}
    if EMB_CACHE.exists():
        try:
            z = np.load(EMB_CACHE)
            cache = dict(zip(z["keys"].tolist(), z["vecs"], strict=True))
        except (OSError, ValueError, KeyError):
            cache = {}
    todo = [i for i, k in enumerate(keys) if k not in cache]
    if todo:
        new = embed([_passage(chunks[i]) for i in todo], "passage")
        for i, v in zip(todo, new, strict=True):
            cache[keys[i]] = v
    vecs = np.stack([cache[k] for k in keys]).astype("float32")
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)
    FAISS_PATH.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(FAISS_PATH))
    # в кэше храним только актуальные фрагменты, чтобы он не рос бесконечно
    np.savez(EMB_CACHE, keys=np.array(keys), vecs=vecs)
    return len(chunks) - len(todo), len(todo)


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
        forms = [f for lg in ("kk", "ru", "en") for f in term.get(lg, [])]
        hit = any((" " in f and f in low) or any(w.startswith(f) for w in words) for f in forms)
        if hit:
            for lang_forms in (term.get(lg, []) for lg in ("kk", "ru", "en")):
                if lang_forms[0] not in out and lang_forms[0] not in low:
                    out.append(lang_forms[0])
    return " ".join(out)


def matched_concepts(query: str, entities_only: bool = False) -> list[list[str]]:
    """Понятия словаря, упомянутые в вопросе: для каждого — все формы на трёх языках.
    entities_only — только имена собственные (памятники, места, личности), помеченные entity: true."""
    low = query.lower()
    words = re.findall(r"\w+", low)
    out = []
    for term in _load_glossary():
        if entities_only and not term.get("entity"):
            continue
        forms = [f for lg in ("kk", "ru", "en") for f in term.get(lg, [])]
        if any((" " in f and f in low) or any(w.startswith(f) for w in words) for f in forms):
            out.append(forms)
    return out


LEXICAL_WEIGHT = 0.025  # максимальная прибавка за одно редкое понятие
LEXICAL_CAP = 0.04
TITLE_BONUS = 0.02  # источник, о котором прямо спрашивают (имя в названии / «ЮНЕСКО» → уровень 1)


PER_SOURCE = 2
# Параллельная фраза на языке интерфейса: пороги подобраны на парах en→ru/kk (итерация 25)
PARALLEL_MIN = 0.85
# Замена фрагмента на версию статьи на языке вопроса (сходство целых фрагментов ниже, чем у предложений)
LOCALIZE_MIN = 0.85
LOCALIZE_MARGIN = 0.03
PARALLEL_MARGIN = 0.03


def _diversify(cands: list, by_lang: bool = False) -> list:
    """Оставляет не больше PER_SOURCE лучших фрагментов на источник (порядок по убыванию оценки сохраняется).
    by_lang — лимит на каждую языковую версию источника отдельно (для проверки текста: у большой статьи
    на трёх языках иначе отрезается именно тот абзац, который решает утверждение)."""
    seen: dict[tuple, int] = {}
    out = []
    for h in cands:
        key = (h.chunk.source_id, h.chunk.lang) if by_lang else (h.chunk.source_id,)
        n = seen.get(key, 0)
        if n < PER_SOURCE:
            out.append(h)
            seen[key] = n + 1
    return out


def split_claims(text: str, max_claims: int = 6) -> list[str]:
    """Делит текст на утверждения (по предложениям) для проверки факта."""
    sents = [x.strip() for x in re.split(r"(?<=[.!?…])\s+|\n+", text) if x.strip()]
    # предмет разговора — понятия первого предложения («мавзолей Ясави»); добавляем их к утверждениям,
    # где предмета нет («It was inscribed in 2003», «строительство завершено»), формами на всех языках
    topic = matched_concepts(sents[0], entities_only=True) if sents else []

    def with_topic(claim: str, extra: list[list[str]] | None = None) -> str:
        # у утверждения есть своё имя собственное («Арыстан баб прожил…») — контекст не нужен
        if matched_concepts(claim, entities_only=True):
            return claim
        have = matched_concepts(claim)
        ctx = [*topic, *[c for c in (extra or []) if c not in topic]]
        miss = [f for forms in ctx if forms not in have for f in forms[:1] + forms[-1:]]
        return f"{claim} ({' '.join(dict.fromkeys(miss))})" if miss else claim

    parts: list[str] = []
    coarse = [s if i == 0 else with_topic(s) for i, s in enumerate(sents) if len(s) > 12]
    for i, sent in enumerate(sents):
        # «…построил Чингисхан, и строительство завершено» — два утверждения через запятую
        sub = [s.strip() for s in re.split(r",\s+(?:и\s+|және\s+|and\s+)?", sent)]
        # казахское «…қабылданды және Есік қорғанынан…» — два утверждения без запятой (только длинные части)
        sub = [y.strip() for x in sub for y in (re.split(r"\s+және\s+", x) if all(
            len(z) >= 30 for z in re.split(r"\s+және\s+", x)) else [x])]
        if len(sub) > 1 and all(len(s) >= 20 for s in sub):
            parts.append(sub[0] if i == 0 else with_topic(sub[0]))
            parts.extend(with_topic(s, matched_concepts(sent)) for s in sub[1:])
        elif len(sent) > 12:
            parts.append(sent if i == 0 else with_topic(sent))
    # дробление по запятым не должно вытеснять последние предложения: если частей больше лимита —
    # по одному поиску на предложение (иначе «…в урочище Тамгалы…» в конце длинного текста не искалось вовсе)
    if len(parts) > max_claims and len(coarse) <= len(parts):
        parts = coarse
    return parts[:max_claims] or [text.strip()]


@dataclass
class Hit:
    chunk: Chunk
    score: float


class Retriever:
    def __init__(self):
        self.chunks = read_chunks()
        self.index = faiss.read_index(str(FAISS_PATH))
        self._low = [f"{c.section}\n{c.text}".lower() for c in self.chunks]
        self._idf: dict[tuple, tuple[set[int], float]] = {}
        # названия источников на всех языках и уровень надёжности — для бонуса «вопрос о самом источнике»
        from app.corpus import load_sources
        srcs = load_sources()
        self._titles = {sid: " ".join(s.title.values()).lower() for sid, s in srcs.items()}
        self._tier = {sid: s.tier for sid, s in srcs.items()}
        # источники, у которых версии на разных языках — самостоятельные тексты (Википедия), а не переводы:
        # для них нельзя подменять фрагмент «тем же абзацем на другом языке»
        self._independent = {sid for sid, s in srcs.items() if (s.meta or {}).get("independent_langs")}
        self._by_src: dict[str, list[int]] = {}
        self._pos: dict[int, int] = {}
        for i, c in enumerate(self.chunks):
            self._by_src.setdefault(c.source_id, []).append(i)
            self._pos[c.id] = i

    def title_sources(self, query: str) -> set[str]:
        """Источники, в названии которых есть имя собственное из вопроса («Коркыт ата» → «Наследие Коркыт ата»)."""
        out = set()
        for forms in matched_concepts(query, entities_only=True):
            pat = re.compile("|".join(r"(?<!\w)" + re.escape(f) for f in forms))
            out |= {sid for sid, title in self._titles.items() if pat.search(title)}
        return out

    def _concept_hits(self, forms: list[str]) -> tuple[set[int], float]:
        """Фрагменты, где встречается понятие (по началу слова), и его нормированный IDF (редкое понятие → ближе к 1)."""
        key = tuple(forms)
        if key not in self._idf:  # результат зависит только от корпуса — считаем один раз на понятие
            pat = re.compile("|".join(r"(?<!\w)" + re.escape(f) for f in forms))
            ids = {i for i, t in enumerate(self._low) if pat.search(t)}
            n = len(self.chunks)
            idf = math.log(n / max(1, len(ids))) / math.log(max(2, n)) if ids else 0.0
            self._idf[key] = (ids, idf)
        return self._idf[key]

    def localize(self, hits: list[Hit], lang: str | None) -> list[Hit]:
        """Фрагменты на другом языке → тот же фрагмент из версии статьи на языке вопроса (перевод издателя),
        чтобы и ответ, и цитаты-доказательства были на одном языке. Замена только при уверенном совпадении
        (по сохранённым векторам, без вызова модели); иначе фрагмент остаётся как есть."""
        if not lang:
            return hits
        out: list[Hit] = []
        seen: set[int] = set()
        for h in hits:
            c = h.chunk
            if c.lang != lang and c.source_id not in self._independent:
                i = self._pos[c.id]
                cands = [j for j in self._by_src.get(c.source_id, []) if self.chunks[j].lang == lang]
                if cands:
                    v = self.index.reconstruct(i)
                    sims = sorted(((float(np.dot(v, self.index.reconstruct(j))), j) for j in cands), reverse=True)
                    best, j = sims[0]
                    second = sims[1][0] if len(sims) > 1 else 0.0
                    # даты/числа оригинала должны быть и в замене — иначе факт мог остаться в соседнем абзаце
                    from app.verify import numbers
                    if (best >= LOCALIZE_MIN and best - second >= LOCALIZE_MARGIN
                            and numbers(c.text) <= numbers(self.chunks[j].text)):
                        h = Hit(self.chunks[j], h.score)
            if h.chunk.id not in seen:
                seen.add(h.chunk.id)
                out.append(h)
        return out

    def passage_with(self, sentence: str, source_id: str, lang: str) -> str | None:
        """Фрагмент той же статьи на языке lang, в котором стоит это предложение (для «Весь фрагмент»)."""
        return next((self.chunks[i].text for i in self._by_src.get(source_id, [])
                     if self.chunks[i].lang == lang and sentence in self.chunks[i].text), None)

    def parallel(self, quote: str, source_id: str, lang: str) -> str | None:
        """Та же фраза из той же статьи на другом языке (статьи каталога переведены самим издателем).

        Возвращает предложение, только если сходство с цитатой высокое, заметно выше следующего кандидата
        и числа совпадают — иначе None (лучше не показать, чем показать не то место).
        """
        from app.verify import numbers  # локально: verify не зависит от поиска
        if source_id in self._independent:
            return None
        sents = [x for i in self._by_src.get(source_id, []) if self.chunks[i].lang == lang
                 for x in re.split(r"(?<=[.!?…])\s+", self.chunks[i].text) if len(x) > 20]
        if not sents or not quote.strip():
            return None
        sims = embed(sents, "passage") @ embed([quote], "passage")[0]
        order = np.argsort(-sims)
        best = float(sims[order[0]])
        second = float(sims[order[1]]) if len(order) > 1 else 0.0
        cand = sents[int(order[0])].strip()
        if best < PARALLEL_MIN or best - second < PARALLEL_MARGIN or numbers(cand) != numbers(quote):
            return None
        return cand

    def lexical_bonus(self, query: str) -> dict[int, float]:
        """Гибридный поиск: прибавка к смысловому сходству за редкие термины вопроса, найденные в тексте фрагмента.
        Частые термины («ЮНЕСКО», «мавзолей») почти ничего не добавляют, редкие («Коркыт», «айтыс») — до 0.025."""
        bonus: dict[int, float] = {}
        for forms in matched_concepts(query):
            ids, idf = self._concept_hits(forms)
            for i in ids:
                bonus[i] = min(LEXICAL_CAP, bonus.get(i, 0.0) + LEXICAL_WEIGHT * idf)
        return bonus

    def search(self, query: str, lang: str | None = None, topic: str | None = None,
               k: int = TOP_K, min_score: float = MIN_SCORE, source_ids: set[str] | None = None,
               per_lang: int = 3, diversify_by_lang: bool = False) -> list[Hit]:
        """source_ids — искать только в этих источниках (например, вопрос о памятнике, выбранном на карте).
        per_lang — сколько лучших фрагментов гарантировать на каждом языке (межъязыковое покрытие)."""
        # Двойной поиск: исходный вопрос + вопрос с переводами ключевых терминов (glossary.yaml).
        # Для каждого фрагмента берём лучшую оценку, поэтому расширение не ухудшает исходные совпадения.
        texts = [query]
        extra = expand_query(query)
        if extra:
            texts.append(f"{query} ({extra})")
        qv = embed(texts, "query")
        # с фильтром по теме/источнику ищем по всему индексу, иначе нужные фрагменты могут не попасть в первые 80
        n = len(self.chunks) if (topic or source_ids) else min(len(self.chunks), 150)
        scores, ids = self.index.search(qv, n)
        best: dict[int, float] = {}
        for row_s, row_i in zip(scores, ids, strict=True):
            for s, i in zip(row_s, row_i, strict=True):
                best[int(i)] = max(best.get(int(i), -1.0), float(s))
        bonus = self.lexical_bonus(query)
        # Источник, о котором прямо спрашивают (имя в названии), всегда попадает в кандидаты и получает прибавку:
        # иначе английский текст ЮНЕСКО проигрывает по межъязыковому сходству статьям, которые лишь упоминают тему.
        about = self.title_sources(query)
        asks_unesco = any(w in query.lower() for w in ("юнеско", "unesco"))
        for sid in about:
            for i in self._by_src.get(sid, []):
                if i not in best:
                    best[i] = float(np.dot(qv[-1], self.index.reconstruct(i)))
        for i in best:
            sid = self.chunks[i].source_id
            extra = (TITLE_BONUS if sid in about else 0.0) + (TITLE_BONUS if asks_unesco and self._tier.get(sid) == 1 else 0.0)
            if extra:
                bonus[i] = bonus.get(i, 0.0) + extra
        cands = []
        for i, s in best.items():
            c = self.chunks[i]
            if (topic and topic not in c.topics) or (source_ids and c.source_id not in source_ids):
                continue
            # межъязыковое сходство у e5 систематически ниже, поэтому для фрагментов на другом языке порог мягче
            thr = min_score if (lang is None or c.lang == lang) else min_score - 0.02
            # порог «нет в базе» — по смысловому сходству; лексическая прибавка только меняет порядок
            if float(s) >= thr:
                cands.append(Hit(c, float(s) + bonus.get(i, 0.0)))
        cands.sort(key=lambda h: -h.score)
        # Межъязыковое покрытие: часть источников есть не на всех языках (например, UNESCO — только en/ru),
        # а сходство между языками у e5 ниже. Поэтому берём лучшие фрагменты в целом
        # и гарантируем по 2 лучших фрагмента на каждом языке; модель переводит ответ сама.
        # Разнообразие: не больше PER_SOURCE фрагментов одного источника, иначе одна длинная статья
        # (на трёх языках) вытесняет другие источники, например страницу ЮНЕСКО.
        cands = _diversify(cands, by_lang=diversify_by_lang)
        picked: list[Hit] = []
        for h in cands[: max(1, k // 2)]:
            picked.append(h)
        for lg in ("kk", "ru", "en"):
            for h in [h for h in cands if h.chunk.lang == lg][:per_lang]:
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


def search_claims(r: "Retriever", text: str, lang: str | None, per_claim: int = 4, limit: int = 18) -> list[Hit]:
    """Проверка факта: каждое утверждение ищется отдельно (смесь утверждений в одном запросе размывает выдачу),
    результаты объединяются без дублей; сначала лучшие фрагменты каждого утверждения по очереди."""
    # одна гарантированная позиция на язык: важна лучшая улика на любом языке (на язык вопроса её переводит localize);
    # с квотой 3 при малом k языки, добавленные последними, отрезались целиком, даже с самым высоким баллом
    lists = [r.search(c, lang=lang, k=per_claim, per_lang=1, diversify_by_lang=True) for c in split_claims(text)]
    out: list[Hit] = []
    seen: set[int] = set()
    for rank in range(max((len(x) for x in lists), default=0)):
        for hits in lists:
            if rank < len(hits) and hits[rank].chunk.id not in seen:
                seen.add(hits[rank].chunk.id)
                out.append(hits[rank])
    return out[:limit]
