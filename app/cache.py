"""Кэш ответов Claude на диске.

Зачем: на репетициях и на демо одни и те же вопросы задаются много раз. Кэш делает повторный ответ
мгновенным и бесплатным, а при сбое сети/API позволяет показать уже проверенный ответ.

Ключ = язык + тема + нормализованный вопрос. Запись действительна, только если не изменились модель,
версия промптов (PROMPT_VERSION) и **собственные фрагменты ответа** (каждый хранится как источник + язык + хэш текста).
Добавление новых источников и сдвиг номеров фрагментов ответ не сбрасывают — только изменение его фрагментов.
Старые записи (с отпечатком всего корпуса) читаются, пока корпус не изменился, и переводятся в новый формат
(`upgrade()`).
Кэшируются только первые вопросы диалога (без истории): ответ на уточнение зависит от контекста.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import tempfile
from pathlib import Path

from app.config import CACHE_PATH, LLM_EFFORT, LLM_MODEL
from app.corpus import Chunk
from app.llm import PROMPT_VERSION, SYSTEM_PROMPT, Answer, Citation, Segment
from app.retriever import Hit

log = logging.getLogger("mura.cache")


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip("?!. ")


def chunk_key(c: Chunk) -> str:
    return f"{c.source_id}|{c.lang}|{c.type}|" + hashlib.sha1(c.text.encode()).hexdigest()[:16]


def model_fingerprint() -> str:
    """Отпечаток модели, effort и версии промптов (PROMPT_VERSION), а не текста промптов.

    Правка текста SYSTEM_PROMPT / FACTCHECK_PROMPT сама по себе кэш НЕ сбрасывает. Если изменение промпта
    должно сделать старые ответы недействительными, увеличьте PROMPT_VERSION в app/llm.py
    (или точечно переведите записи через `AnswerCache.migrate_prompt`).
    """
    return hashlib.sha256(f"{LLM_MODEL}|{LLM_EFFORT}|{PROMPT_VERSION}".encode()).hexdigest()[:16]


def fingerprint(chunks: list[Chunk]) -> str:
    h = hashlib.sha256()
    for c in chunks:
        h.update(f"{c.id}|{c.source_id}|{c.lang}|{c.type}|{c.text}".encode())
    h.update(f"{LLM_MODEL}|{LLM_EFFORT}|{SYSTEM_PROMPT}".encode())
    return h.hexdigest()[:16]


class AnswerCache:
    def __init__(self, chunks: list[Chunk], path: Path = CACHE_PATH):
        self.path = path
        self.chunks = chunks
        self.fp = fingerprint(chunks)          # старый формат: отпечаток всего корпуса
        self.mfp = model_fingerprint()         # новый формат: модель и промпт
        self.by_key = {chunk_key(ch): ch for ch in chunks}
        self.data: dict = {}
        if path.exists():
            try:
                self.data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                log.warning("Answer cache is unreadable, starting empty")
                self.data = {}

    @staticmethod
    def key(question: str, lang: str, topic: str | None) -> str:
        return f"{lang}|{topic or 'all'}|{normalize(question)}"

    def get(self, question: str, lang: str, topic: str | None) -> Answer | None:
        e = self.data.get(self.key(question, lang, topic))
        if not e:
            return None
        try:
            if "hit_keys" in e:
                if e.get("mfp") != self.mfp or any(k not in self.by_key for k in e["hit_keys"]):
                    return None  # модель/промпт сменились или изменился один из собственных фрагментов ответа
                hits = [Hit(self.by_key[k], s) for k, s in zip(e["hit_keys"], e["scores"], strict=True)]
            else:
                if e.get("fp") != self.fp:
                    return None
                hits = [Hit(self.chunks[i], s) for i, s in zip(e["hit_ids"], e["scores"], strict=True)]
            segs = [Segment(s["text"], [Citation(c[0], c[1]) for c in s["cites"]]) for s in e["segments"]]
        except (IndexError, KeyError, TypeError, ValueError):
            return None
        return Answer(segs, hits, model=e.get("model", ""), truncated=e.get("truncated", False), cached=True)

    def put(self, question: str, lang: str, topic: str | None, ans: Answer) -> None:
        if ans.error or ans.offline or ans.cached or not ans.segments:
            return
        self.data[self.key(question, lang, topic)] = {
            "mfp": self.mfp,
            "hit_keys": [chunk_key(h.chunk) for h in ans.hits],
            "scores": [round(h.score, 4) for h in ans.hits],
            "segments": [{"text": s.text, "cites": [[c.hit_index, c.cited_text] for c in s.citations]} for s in ans.segments],
            "model": ans.model,
            "truncated": ans.truncated,
        }
        self._save()

    def upgrade(self) -> int:
        """Переводит записи старого формата, действительные для текущего корпуса, в новый формат."""
        n = 0
        for k, e in list(self.data.items()):
            if "hit_keys" in e or e.get("fp") != self.fp:
                continue
            try:
                keys = [chunk_key(self.chunks[i]) for i in e["hit_ids"]]
            except (IndexError, KeyError, TypeError):
                continue
            new = {kk: v for kk, v in e.items() if kk not in ("fp", "hit_ids")}
            new.update(mfp=self.mfp, hit_keys=keys)
            self.data[k] = new
            n += 1
        if n:
            self._save()
        return n

    def migrate_prompt(self, old_mfp: str, banned: re.Pattern) -> tuple[int, int]:
        """Разовый перевод записей нового формата с `old_mfp` на текущий `self.mfp`.

        Запись, текст которой (все сегменты подряд) совпадает с `banned`, не трогается: она устаревает и будет
        сгенерирована заново. Ничего не удаляется. Возвращает (сохранено, оставлено устаревшими).
        """
        kept = stale = 0
        for e in self.data.values():
            if "hit_keys" not in e or e.get("mfp") != old_mfp:
                continue
            text = "".join(s.get("text", "") for s in e.get("segments", []))
            if banned.search(text):
                stale += 1
            else:
                e["mfp"] = self.mfp
                kept += 1
        self._save()
        return kept, stale

    def _save(self) -> None:
        # атомарная запись: при сбое не остаётся полуфайла
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            log.exception("Could not write answer cache")
