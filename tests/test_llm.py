"""Генерация ответа с подменой Claude: без сети и без затрат."""
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app import llm
from app.corpus import Chunk, Source
from app.retriever import Hit

REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(cls, code, msg="err"):
    return cls(msg, response=httpx2.Response(code, request=REQ), body=None)


SOURCES = {"s": Source(id="s", ref=1, topics=["turkestan"], author="UNESCO", title={"en": "Yasawi"},
                       url={"en": "https://whc.unesco.org/en/list/1103/"}, license="", default_type="fact")}
HITS = [Hit(Chunk(0, "s", "en", "", "Construction was halted in 1405, with the death of Timur.", "fact", ["turkestan"]), 0.9),
        Hit(Chunk(1, "s", "en", "", "A blue bull destroyed the walls.", "legend", ["turkestan"]), 0.85)]


def message(blocks, stop_reason="end_turn"):
    return SimpleNamespace(content=blocks, stop_reason=stop_reason, model="claude-opus-5-5")


def text_block(text, cites=()):
    return SimpleNamespace(type="text", text=text,
                           citations=[SimpleNamespace(document_index=i, cited_text=q) for i, q in cites])


class FakeStream:
    def __init__(self, final=None, error=None, deltas=()):
        self.final, self.error, self.deltas = final, error, deltas

    def __enter__(self):
        if self.error:
            raise self.error
        return self

    def __exit__(self, *a):
        return False

    @property
    def text_stream(self):
        return iter(self.deltas)

    def get_final_message(self):
        return self.final


class FakeClient:
    """Отдаёт заранее заданные потоки по очереди (beta-вызов, затем обычный)."""

    def __init__(self, streams, **kwargs):
        self.kwargs = kwargs
        self._streams = list(streams)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._next("beta")))
        self.messages = SimpleNamespace(stream=self._next("plain"))

    def _next(self, kind):
        def f(**kw):
            self.calls.append((kind, kw))
            return self._streams.pop(0)
        return f


@pytest.fixture
def fake(monkeypatch):
    holder = {}

    def install(*streams):
        def factory(**kwargs):
            holder["client"] = FakeClient(streams, **kwargs)
            return holder["client"]
        monkeypatch.setattr(llm.anthropic, "Anthropic", factory)
        return holder
    return install


def test_answer_with_citations(fake):
    final = message([text_block("Built by order of Timur; halted in 1405.", [(0, "halted in 1405")]),
                     text_block(" Legend: a bull.", [(1, "A blue bull")])])
    h = fake(FakeStream(final, deltas=["Built", " by"]))
    seen = []
    ans = llm.generate("why unfinished?", HITS, SOURCES, "en", on_text=seen.append)
    assert ans.error is None and seen == ["Built", " by"]
    assert ans.used_hit_indices() == [0, 1]
    assert "1405" in ans.text
    # документы переданы с включёнными цитатами, тип «предание» виден модели
    docs = h["client"].calls[0][1]["messages"][-1]["content"]
    assert all(d.get("citations") == {"enabled": True} for d in docs if d["type"] == "document")
    assert "FOLK LEGEND" in docs[1]["context"]
    assert "Source reliability:" in docs[0]["context"]


def test_client_has_bounded_timeout_and_retries(fake):
    h = fake(FakeStream(message([text_block("ok", [(0, "halted")])])))
    llm.generate("q", HITS, SOURCES, "en")
    kw = h["client"].kwargs
    assert 0 < kw["timeout"] <= 120 and kw["max_retries"] <= 3


def test_no_hits_skips_api(fake):
    h = fake()
    ans = llm.generate("q", [], SOURCES, "en")
    assert ans.hits == [] and "client" not in h


@pytest.mark.parametrize("err,code", [
    (status_error(anthropic.AuthenticationError, 401), "auth"),
    (status_error(anthropic.RateLimitError, 429), "rate_limit"),
    (anthropic.APITimeoutError(request=REQ), "timeout"),
    (anthropic.APIConnectionError(request=REQ), "connection"),
    (status_error(anthropic.InternalServerError, 500), "api:500"),
    (status_error(anthropic.BadRequestError, 400, "Your credit balance is too low to access the Anthropic API."), "billing"),
])
def test_api_errors_are_mapped(fake, err, code):
    fake(FakeStream(error=err))
    ans = llm.generate("q", HITS, SOURCES, "en")
    assert ans.error == code and ans.hits == HITS


def test_unexpected_exception_does_not_crash(fake):
    fake(FakeStream(error=RuntimeError("boom with internal details")))
    ans = llm.generate("q", HITS, SOURCES, "en")
    assert ans.error == "unexpected"


def test_fallback_param_rejected_retries_without_it(fake):
    h = fake(FakeStream(error=status_error(anthropic.BadRequestError, 400, "fallbacks: unknown parameter")),
             FakeStream(message([text_block("ok", [(0, "halted")])])))
    ans = llm.generate("q", HITS, SOURCES, "en")
    assert ans.error is None
    assert [c[0] for c in h["client"].calls] == ["beta", "plain"]
    assert "fallbacks" not in h["client"].calls[1][1]


def test_refusal(fake):
    fake(FakeStream(message([], stop_reason="refusal")))
    assert llm.generate("q", HITS, SOURCES, "en").error == "refusal"


def test_empty_answer_is_reported(fake):
    fake(FakeStream(message([text_block("   ")])))
    assert llm.generate("q", HITS, SOURCES, "en").error == "empty"


def test_truncated_answer_is_flagged(fake):
    fake(FakeStream(message([text_block("Partial answer", [(0, "halted")])], stop_reason="max_tokens")))
    ans = llm.generate("q", HITS, SOURCES, "en")
    assert ans.truncated and ans.error is None and ans.text


def test_invalid_citation_index_ignored(fake):
    fake(FakeStream(message([text_block("x", [(7, "nope"), (0, "halted")])])))
    ans = llm.generate("q", HITS, SOURCES, "en")
    assert ans.used_hit_indices() == [0]


def test_factcheck_mode_uses_own_prompt_and_no_history(fake):
    h = fake(FakeStream(message([text_block("[CONTRADICTED] «built by Genghis Khan» — UNESCO: by order of Timur.",
                                             [(0, "halted in 1405")])])))
    hist = [{"role": "user", "content": "earlier question"}, {"role": "assistant", "content": "earlier answer"}]
    ans = llm.generate("Built by Genghis Khan", HITS, SOURCES, "en", history=hist, mode="factcheck")
    kw = h["client"].calls[0][1]
    assert "FACT-CHECK" in kw["system"] and "[NOT_FOUND]" in kw["system"]
    assert len(kw["messages"]) == 1  # история чата в проверку факта не попадает
    assert ans.text.startswith("[CONTRADICTED]")


def test_prompts_forbid_unestablished_majority_claims():
    for prompt in (llm.SYSTEM_PROMPT, llm.FACTCHECK_PROMPT):
        assert llm.NO_MAJORITY_RULE in prompt
        assert "most sources" in prompt and "большинство источников" in prompt and "дереккөздердің көпшілігі" in prompt
        assert "name the specific sources" in prompt
        prompt.format(lang_name="English")  # правило не ломает подстановку языка
    assert llm.PROMPT_VERSION
