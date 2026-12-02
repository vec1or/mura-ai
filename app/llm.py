"""Генерация ответа: Claude + найденные фрагменты как документы с включёнными цитатами (Citations API).

Каждый фрагмент передаётся отдельным документом. Claude возвращает текст, в котором утверждения
привязаны к точной цитате (cited_text) из конкретного фрагмента — это и есть «проверяемый ответ».
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

import anthropic

from app.config import LLM_EFFORT, LLM_MODEL
from app.corpus import Source
from app.retriever import Hit

log = logging.getLogger("mura.llm")

# Ограничения для живого демо: не ждать минутами и не уходить в бесконечные повторы.
REQUEST_TIMEOUT_S = 60.0
MAX_RETRIES = 2

LANG_NAMES = {"kk": "Kazakh (қазақ тілі)", "ru": "Russian", "en": "English"}
# Уровень надёжности источника (см. corpus.Source.tier) — модель должна знать его, чтобы при расхождении
# опираться на ЮНЕСКО и научные/музейные публикации, а энциклопедию использовать как вспомогательный источник.
TIER_LABEL = {1: "UNESCO (international heritage body) — highest reliability",
              2: "scholarly / museum publication — high reliability",
              3: "encyclopedia (Wikipedia) — secondary, use only as supporting source"}
TYPE_LABEL = {"fact": "historical source information", "legend": "FOLK LEGEND / oral tradition (not a verified historical fact)"}

# Bump PROMPT_VERSION whenever a prompt change must invalidate cached answers (see app.cache.model_fingerprint).
PROMPT_VERSION = "2026-12-02-no-majority"

NO_MAJORITY_RULE = ('Never write phrases like "most sources", "the majority of sources", "большинство источников" '
                    'or "дереккөздердің көпшілігі" unless that count is actually established from the provided documents. '
                    'Instead name the specific sources (author / organisation) and state where they agree and where they disagree.')

ONE_LANGUAGE_RULE = ('Never paste sentences or phrases from a document written in another language into your text: '
                     'translate them into {lang_name}. The original wording is shown to the user separately in the evidence cards.')

SYSTEM_PROMPT = """You are Mura AI, a careful guide to the history and cultural heritage of Kazakhstan and Central Asia (monuments, ancient cities, archaeology, folklore). Your audience is school and university students and museum visitors.

Rules:
1. Answer ONLY from the documents provided in the user turn. Do not add facts, dates, numbers or names from your own memory, even if you are sure.
2. Every factual claim must be supported by a citation to a document.
3. Each document has a material type in its context. If you use a document marked FOLK LEGEND, say explicitly that this is a folk legend / tradition ("По народному преданию…", "Халық аңызы бойынша…", "According to a folk legend…") and never present it as historical fact. Keep historical information and legends clearly separated. If sources disagree or a date is a researchers' interpretation, say so.
3a. Each document also has a source reliability level in its context. When an encyclopedia document disagrees with a UNESCO or scholarly document, follow the UNESCO / scholarly one and mention the discrepancy briefly.
4. If the documents do not contain enough information to answer, say so plainly in one or two sentences and suggest a related topic the documents do cover. Do not guess.
5. Write in {lang_name} only, even when the documents are in another language: translate faithfully, keep proper names, dates and numbers exactly as in the documents.
6. Write for curious teenagers and students: start with a one-sentence direct answer, then at most 2–3 short paragraphs (about 120 words in total). Vivid but precise language, no academic jargon, no headings, no preamble.
7. """ + NO_MAJORITY_RULE + "\n8. " + ONE_LANGUAGE_RULE

FACTCHECK_PROMPT = """You are Mura AI in FACT-CHECK mode. The user gives a claim or a paragraph about the history or culture of Kazakhstan (often written by another AI chatbot or taken from the internet). Check it ONLY against the documents provided in the user turn.

Procedure:
1. Split the text into separate checkable statements (max 6). Skip opinions and filler.
2. For each statement write one short paragraph that starts with exactly one verdict tag, then the statement in quotes, then a one-sentence explanation with a citation to the document that decides it:
   [SUPPORTED] — the documents confirm it;
   [CONTRADICTED] — the documents say something different (state what they say, with the correct date/name/number exactly as in the document);
   [LEGEND] — the documents present it as a folk legend / tradition, not as a historical fact;
   [NOT_FOUND] — the documents neither confirm nor contradict it (do not use your own knowledge to judge it).
3. Finish with one line starting with [SUMMARY] giving the overall verdict in a few words.
If documents disagree, decide by the UNESCO / scholarly document rather than the encyclopedia (see source reliability in each document's context) and mention the discrepancy.
""" + NO_MAJORITY_RULE + "\n" + ONE_LANGUAGE_RULE + """
Never use knowledge outside the documents. Keep the verdict tags in English exactly as written; write everything else in {lang_name}. No headings, no preamble."""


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
    truncated: bool = False  # ответ обрезан по max_tokens
    cached: bool = False  # ответ взят из кэша (app/cache.py)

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
            "context": f"Material type: {TYPE_LABEL[c.type]}. Source reliability: {TIER_LABEL.get(src.tier, TIER_LABEL[2])}. "
                       f"Language of fragment: {c.lang}.",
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
             history: list[dict] | None = None, on_text: Callable[[str], None] | None = None,
             mode: str = "answer") -> Answer:
    """mode: "answer" — ответ на вопрос; "factcheck" — проверка утверждения по источникам."""
    if not hits:
        return Answer([], hits)
    client = anthropic.Anthropic(timeout=REQUEST_TIMEOUT_S, max_retries=MAX_RETRIES)
    kwargs = dict(
        model=LLM_MODEL,
        max_tokens=8000,
        system=(FACTCHECK_PROMPT if mode == "factcheck" else SYSTEM_PROMPT).format(lang_name=LANG_NAMES[lang]),
        output_config={"effort": LLM_EFFORT},
        messages=_build_messages(question, hits, sources, [] if mode == "factcheck" else (history or [])),
    )

    def run(stream_mgr):
        with stream_mgr as stream:
            for delta in stream.text_stream:
                if on_text:
                    on_text(delta)
            return stream.get_final_message()

    try:
        try:
            final = run(_stream(client, **kwargs))
        except anthropic.BadRequestError as e:
            # API/SDK не принял параметр fallbacks — повторяем тот же запрос без него (один раз)
            if "fallback" not in str(e).lower():
                raise
            final = run(client.messages.stream(**kwargs))
    except anthropic.AuthenticationError:
        log.warning("Claude API: ключ не принят (401)")
        return Answer([], hits, error="auth")
    except anthropic.RateLimitError:
        log.warning("Claude API: превышен лимит запросов (429)")
        return Answer([], hits, error="rate_limit")
    except anthropic.APITimeoutError:
        log.warning("Claude API: таймаут")
        return Answer([], hits, error="timeout")
    except anthropic.APIConnectionError:
        log.warning("Claude API: нет соединения")
        return Answer([], hits, error="connection")
    except anthropic.APIStatusError as e:
        msg = str(getattr(e, "message", "") or e)
        # закончился баланс API: отдельный код, чтобы сайт сказал понятно, а автор увидел причину в логе
        if "credit balance" in msg.lower():
            log.warning("Claude API: закончился баланс (пополните в Plans & Billing)")
            return Answer([], hits, error="billing")
        log.warning("Claude API: ошибка %s: %s", e.status_code, msg[:200])
        return Answer([], hits, error=f"api:{e.status_code}")
    except Exception:  # noqa: BLE001 — пользователю не показываем внутренние детали, только в лог
        log.exception("Unexpected error while generating answer")
        return Answer([], hits, error="unexpected")
    if final.stop_reason == "refusal":
        return Answer([], hits, model=final.model, error="refusal")
    segments = _parse(final, hits)
    if not "".join(s.text for s in segments).strip():
        return Answer([], hits, model=final.model, error="empty")
    return Answer(segments, hits, model=final.model, truncated=final.stop_reason == "max_tokens")


def offline_answer(hits: list[Hit]) -> Answer:
    """Режим без LLM: показываем найденные фрагменты как есть (для демо без интернета/ключа)."""
    return Answer([], hits, offline=True)
