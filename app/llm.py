"""Генерация ответа: Claude + найденные фрагменты как документы с включёнными цитатами (Citations API).

Каждый фрагмент передаётся отдельным документом. Claude возвращает текст, в котором утверждения
привязаны к точной цитате (cited_text) из конкретного фрагмента — это и есть «проверяемый ответ».
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterator

import anthropic

from app.config import LLM_EFFORT, LLM_MODEL
from app.corpus import Source
from app.retriever import Hit

LANG_NAMES = {"kk": "Kazakh (қазақ тілі)", "ru": "Russian", "en": "English"}
TYPE_LABEL = {"fact": "historical source information", "legend": "FOLK LEGEND / oral tradition (not a verified historical fact)"}

SYSTEM_PROMPT = """You are Mura AI, a careful guide to the history and culture of Kazakhstan (pilot topics: Turkestan and the Mausoleum of Khoja Ahmed Yasawi; Otrar, the Otrar oasis and the Arystan Bab mausoleum). Your audience is school and university students and museum visitors.

Rules:
1. Answer ONLY from the documents provided in the user turn. Do not add facts, dates, numbers or names from your own memory, even if you are sure.
2. Every factual claim must be supported by a citation to a document.
3. Each document has a material type in its context. If you use a document marked FOLK LEGEND, say explicitly that this is a folk legend / tradition ("По народному преданию…", "Халық аңызы бойынша…", "According to a folk legend…") and never present it as historical fact. Keep historical information and legends clearly separated.
4. If the documents do not contain enough information to answer, say so plainly in one or two sentences and suggest what the user could ask about instead (Yasawi mausoleum, Otrar, Arystan Bab). Do not guess.
5. Write in {lang_name} only, even when the documents are in another language: translate faithfully, keep proper names, dates and numbers exactly as in the documents.
6. Be concise: 2–5 short paragraphs or a short list. Plain language for students. No headings, no preamble."""


@dataclass
class Citation:
    hit_index: int  # индекс в списке hits
    cited_text: str


@dataclass
class Segment:
    text: str
    citations: list[Citation] = field(default_factory=list)


@dataclass
class Answer:
    segments: list[Segment]
    hits: list[Hit]
    model: str = ""
    error: str | None = None
    offline: bool = False

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.segments)

    def used_hit_indices(self) -> list[int]:
        seen: list[int] = []
        for s in self.segments:
            for c in s.citations:
                if c.hit_index not in seen:
                    seen.append(c.hit_index)
        return seen


def _documents(hits: list[Hit], sources: dict[str, Source]) -> list[dict]:
    docs = []
    for n, h in enumerate(hits, 1):
        c = h.chunk
        src = sources[c.source_id]
        docs.append({
            "type": "document",
            "source": {"type": "text", "media_type": "text/plain", "data": c.text},
            "title": f"[{n}] {src.author} — {src.title_for(c.lang)}" + (f" / {c.section}" if c.section else ""),
            "context": f"Material type: {TYPE_LABEL[c.type]}. Language of fragment: {c.lang}.",
            "citations": {"enabled": True},
        })
    return docs


def _build_messages(question: str, hits, sources, history) -> list[dict]:
    msgs: list[dict] = []
    for turn in history[-4:]:
        msgs.append({"role": turn["role"], "content": turn["content"]})
    content = _documents(hits, sources) + [{"type": "text", "text": question}]
    msgs.append({"role": "user", "content": content})
    return msgs


def _parse(message, hits: list[Hit]) -> list[Segment]:
    segs = []
    for block in message.content:
        if block.type != "text":
            continue
        cits = []
        for c in getattr(block, "citations", None) or []:
            idx = getattr(c, "document_index", None)
            if idx is not None and 0 <= idx < len(hits):
                cits.append(Citation(idx, c.cited_text))
        segs.append(Segment(block.text, cits))
    return segs


def _stream(client: anthropic.Anthropic, **kwargs):
    """Пробуем с серверным fallback (при отказе модели запрос продолжит резервная модель); если SDK/API не поддерживает — без него."""
    try:
        return client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    except (TypeError, anthropic.BadRequestError):
        return client.messages.stream(**kwargs)


def generate(question: str, hits: list[Hit], sources: dict[str, Source], lang: str,
             history: list[dict] | None = None, on_text: Callable[[str], None] | None = None) -> Answer:
    if not hits:
        return Answer([], hits)
    client = anthropic.Anthropic()
    kwargs = dict(
        model=LLM_MODEL,
        max_tokens=8000,
        system=SYSTEM_PROMPT.format(lang_name=LANG_NAMES[lang]),
        output_config={"effort": LLM_EFFORT},
        messages=_build_messages(question, hits, sources, history or []),
    )
    try:
        try:
            stream_mgr = _stream(client, **kwargs)
            with stream_mgr as stream:
                for delta in stream.text_stream:
                    if on_text:
                        on_text(delta)
                final = stream.get_final_message()
        except anthropic.BadRequestError as e:
            if "fallback" not in str(e).lower():
                raise
            with client.messages.stream(**kwargs) as stream:
                for delta in stream.text_stream:
                    if on_text:
                        on_text(delta)
                final = stream.get_final_message()
    except anthropic.AuthenticationError:
        return Answer([], hits, error="auth")
    except anthropic.RateLimitError:
        return Answer([], hits, error="rate_limit")
    except anthropic.APIConnectionError:
        return Answer([], hits, error="connection")
    except anthropic.APIStatusError as e:
        return Answer([], hits, error=f"api:{e.status_code}")
    if final.stop_reason == "refusal":
        return Answer([], hits, model=final.model, error="refusal")
    return Answer(_parse(final, hits), hits, model=final.model)


def offline_answer(hits: list[Hit]) -> Answer:
    """Режим без LLM: показываем найденные фрагменты как есть (для демо без интернета/ключа)."""
    return Answer([], hits, offline=True)
