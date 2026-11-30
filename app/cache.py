"""Кэш ответов Claude на диске.

Зачем: на репетициях и на демо одни и те же вопросы задаются много раз. Кэш делает повторный ответ
мгновенным и бесплатным, а при сбое сети/API позволяет показать уже проверенный ответ.

Ключ = язык + тема + нормализованный вопрос. Запись действительна, только если не изменились
корпус (тексты фрагментов), модель и системный промпт — иначе она игнорируется.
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
from app.llm import SYSTEM_PROMPT, Answer, Citation, Segment
from app.retriever import Hit

log = logging.getLogger("mura.cache")


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower()).rstrip("?!. ")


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
        self.fp = fingerprint(chunks)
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
        if not e or e.get("fp") != self.fp:
            return None
        try:
            hits = [Hit(self.chunks[i], s) for i, s in zip(e["hit_ids"], e["scores"], strict=True)]
            segs = [Segment(s["text"], [Citation(c[0], c[1]) for c in s["cites"]]) for s in e["segments"]]
        except (IndexError, KeyError, TypeError, ValueError):
            return None
        return Answer(segs, hits, model=e.get("model", ""), truncated=e.get("truncated", False), cached=True)

    def put(self, question: str, lang: str, topic: str | None, ans: Answer) -> None:
        if ans.error or ans.offline or ans.cached or not ans.segments:
            return
        self.data[self.key(question, lang, topic)] = {
            "fp": self.fp,
            "hit_ids": [h.chunk.id for h in ans.hits],
            "scores": [round(h.score, 4) for h in ans.hits],
            "segments": [{"text": s.text, "cites": [[c.hit_index, c.cited_text] for c in s.citations]} for s in ans.segments],
            "model": ans.model,
            "truncated": ans.truncated,
        }
        self._save()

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
