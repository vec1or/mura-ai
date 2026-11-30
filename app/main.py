"""Mura AI — Streamlit-интерфейс. Запуск: streamlit run app/main.py"""
from __future__ import annotations

import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402
import yaml  # noqa: E402

from app import config  # noqa: E402
from app.cache import AnswerCache  # noqa: E402
from app.corpus import Chunk, load_sources  # noqa: E402
from app.i18n import LANG_LABELS, t  # noqa: E402
from app.llm import Answer, generate, offline_answer  # noqa: E402
from app.retriever import Retriever  # noqa: E402
from app.verify import check_answer  # noqa: E402

st.set_page_config(page_title="Mura AI", page_icon="🕌", layout="wide")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stChatMessage { font-family: 'Noto Sans', sans-serif; }
.mura-title { font-size: 2.6rem; font-weight: 700; color: #1B3A3F; margin-bottom: 0; line-height: 1.1; }
.mura-tag { color: #4A6468; font-size: 1.05rem; margin-top: .2rem; margin-bottom: 1rem; }
.badge { display:inline-block; padding: 2px 9px; border-radius: 999px; font-size: .78rem; font-weight: 600; margin-right: 6px; }
.badge-fact { background: #DCEFEE; color: #1F7A7A; }
.badge-legend { background: #F6E1D8; color: #A4502F; }
.badge-lang { background: #ECE7DD; color: #4A6468; }
.card { border: 1px solid #E3DCCF; border-left: 4px solid #1F7A7A; background: #FFFDF9; border-radius: 8px; padding: 12px 14px; margin: 8px 0; }
.card.legend { border-left-color: #B0583A; }
.card-title { font-weight: 600; color: #1B3A3F; margin: 6px 0 4px 0; }
.card-text { color: #2B3B3D; font-size: .92rem; line-height: 1.5; white-space: pre-wrap; }
.card-text mark { background: #FBE8A6; padding: 0 2px; border-radius: 3px; }
.cite { color: #1F7A7A; font-weight: 700; font-size: .8em; vertical-align: super; margin-left: 1px; }
.small { color: #6B7F82; font-size: .82rem; }
.unverified { text-decoration: underline dotted #B0583A; text-underline-offset: 3px; }
.unverified-mark { color: #B0583A; font-size: .8em; vertical-align: super; cursor: help; }
.verify-ok { color: #1F7A7A; font-size: .85rem; margin-top: .3rem; }
.verify-warn { color: #A4502F; font-size: .85rem; margin-top: .3rem; }
.quest-ok { background:#DCEFEE; padding:10px 14px; border-radius:8px; color:#1B3A3F; }
.quest-bad { background:#F6E1D8; padding:10px 14px; border-radius:8px; color:#5A2A18; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading Mura AI…")
def get_retriever() -> Retriever:
    r = Retriever()
    r.search("warmup", k=1)  # прогрев модели эмбеддингов
    return r


@st.cache_resource
def get_cache(_chunks) -> AnswerCache:
    return AnswerCache(_chunks)


@st.cache_data
def get_sources():
    return load_sources()


@st.cache_data
def get_quest():
    return yaml.safe_load(config.QUEST_YAML.read_text(encoding="utf-8"))


# ---------------- состояние ----------------
ss = st.session_state
ss.setdefault("lang", "ru")
ss.setdefault("messages", [])  # [{"role", "content", "answer"}]
ss.setdefault("quest", {})
ss.setdefault("pending", None)

if not (config.FAISS_PATH.exists() and config.DB_PATH.exists()):
    st.error("Mura AI: база не собрана. Выполните `python scripts/build_index.py` и перезапустите приложение. "
             "/ Index not built: run `python scripts/build_index.py`.")
    st.stop()
sources = get_sources()
retriever = get_retriever()
cache = get_cache(retriever.chunks)

# ---------------- боковая панель ----------------
with st.sidebar:
    lang = st.radio(
        "🌐 Тіл · Язык · Language",
        options=list(LANG_LABELS),
        format_func=LANG_LABELS.get,
        horizontal=True,
        key="lang",
    )
    topic_opts = [None, "turkestan", "otrar"]
    topic = st.selectbox(
        t("topic", lang),
        topic_opts,
        format_func=lambda x: t("topic_all", lang) if x is None else t(f"topic_{x}", lang),
    )
    st.divider()
    online = config.has_api_key()
    if online:
        st.caption(f"🟢 {t('mode_llm', lang)}: `{config.LLM_MODEL}`")
    else:
        st.caption(f"🟡 {t('mode_offline', lang)}")
    st.caption(f"📚 {len(sources)} · {len(retriever.chunks)} {t('fragments', lang)}")
    if st.button(t("clear", lang), use_container_width=True):
        ss.messages = []
        st.rerun()

st.markdown('<div class="mura-title">Mura AI</div>', unsafe_allow_html=True)
st.markdown(f'<div class="mura-tag">{t("tagline", lang)}</div>', unsafe_allow_html=True)


# ---------------- отрисовка ----------------
def type_badge(c: Chunk) -> str:
    return f'<span class="badge badge-{c.type}">{t("type_" + c.type, lang)}</span>'


def highlight(text: str, quotes: list[str]) -> str:
    out = html.escape(text)
    for q in sorted(set(quotes), key=len, reverse=True):
        q = q.strip()
        if len(q) < 8:
            continue
        eq = html.escape(q)
        if eq in out:
            out = out.replace(eq, f"<mark>{eq}</mark>", 1)
    return out


def chunk_card(c: Chunk, num: int | None = None, quotes: list[str] | None = None) -> str:
    src = sources[c.source_id]
    head = f"[{num}] " if num else ""
    sec = f" · {html.escape(c.section)}" if c.section and c.section != src.title_for(c.lang) else ""
    url = src.url_for(c.lang)
    return (
        f'<div class="card {c.type}">'
        f'{type_badge(c)}<span class="badge badge-lang">{c.lang.upper()}</span>'
        f'<div class="card-title">{head}{html.escape(src.author)} — {html.escape(src.title_for(c.lang))}{sec}</div>'
        f'<div class="card-text">{highlight(c.text, quotes or [])}</div>'
        f'<div class="small"><a href="{url}" target="_blank">{t("open_source", lang)} ↗</a> · {html.escape(src.license)}</div>'
        f"</div>"
    )


def render_answer(ans: Answer):
    if ans.offline or ans.error:
        if ans.error == "auth":
            st.warning(t("err_auth", lang))
        elif ans.error:
            st.warning(t("err_generic", lang) + f" ({ans.error})")
        else:
            st.info(t("offline_note", lang))
        if not ans.hits:
            st.markdown(t("no_answer", lang))
        for i, h in enumerate(ans.hits[:4], 1):
            st.markdown(chunk_card(h.chunk, i), unsafe_allow_html=True)
        return
    if not ans.hits:
        st.markdown(t("no_answer", lang))
        return
    used = ans.used_hit_indices()
    num = {hi: n for n, hi in enumerate(used, 1)}
    checks = check_answer(ans.segments, ans.hits)
    parts = []
    for seg, chk in zip(ans.segments, checks, strict=True):
        body = html.escape(seg.text).replace("\n", "  \n")
        if not chk.ok:
            # дата/число без подтверждения цитатой — подчёркиваем и объясняем во всплывающей подсказке
            tip = html.escape(t("unverified_tip", lang) + (": " + ", ".join(sorted(chk.unmatched)) if chk.unmatched else ""))
            body = f'<span class="unverified" title="{tip}">{body}</span><span class="unverified-mark" title="{tip}">⚠</span>'
        parts.append(body)
        marks = []
        for c in seg.citations:
            m = f'<span class="cite">[{num[c.hit_index]}]</span>'
            if m not in marks:
                marks.append(m)
        parts.append("".join(marks))
    st.markdown("".join(parts), unsafe_allow_html=True)
    n_fact = sum(c.has_facts for c in checks)
    n_bad = sum(not c.ok for c in checks)
    if n_bad:
        st.markdown(f'<div class="verify-warn">⚠ {t("verify_warn", lang).format(n=n_bad)}</div>', unsafe_allow_html=True)
    elif n_fact:
        st.markdown(f'<div class="verify-ok">✓ {t("verify_ok", lang)}</div>', unsafe_allow_html=True)
    if ans.truncated:
        st.caption(t("truncated", lang))
    if used:
        with st.expander(f"📎 {t('sources_used', lang)} ({len(used)})", expanded=True):
            for hi in used:
                quotes = [c.cited_text for s in ans.segments for c in s.citations if c.hit_index == hi]
                st.markdown(chunk_card(ans.hits[hi].chunk, num[hi], quotes), unsafe_allow_html=True)
    rest = [h for i, h in enumerate(ans.hits) if i not in used]
    if rest:
        with st.expander(f"🔎 {t('also_found', lang)} ({len(rest)})"):
            for h in rest:
                st.markdown(chunk_card(h.chunk), unsafe_allow_html=True)
                st.caption(f"score {h.score:.3f}")


def retrieval_query(question: str) -> str:
    # для коротких уточняющих вопросов добавляем предыдущий вопрос пользователя
    prev = [m["content"] for m in ss.messages if m["role"] == "user"]
    if len(question.split()) < 5 and len(prev) >= 2:
        return prev[-2] + " " + question
    return question


def answer_question(question: str):
    ss.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant", avatar="🕌"):
        with st.spinner(t("searching", lang)):
            hits = retriever.search(retrieval_query(question), lang=lang, topic=topic)
        history = [{"role": m["role"], "content": m["content"]} for m in ss.messages[:-1] if m["content"]]
        # первый вопрос диалога: сначала кэш (мгновенно, бесплатно, работает и без сети)
        cached = cache.get(question, lang, topic) if not history else None
        if not hits:
            ans = Answer([], [])
        elif cached:
            ans = cached
        elif not config.has_api_key():
            ans = offline_answer(hits)
        else:
            box = st.empty()
            buf = []

            def on_text(d):
                buf.append(d)
                box.markdown("".join(buf) + " ▌")

            ans = generate(question, hits, sources, lang, history=history, on_text=on_text)
            box.empty()
            if not history:
                cache.put(question, lang, topic, ans)
        render_answer(ans)
        if ans.cached:
            st.caption(f"⚡ {t('from_cache', lang)}")
    ss.messages.append({"role": "assistant", "content": ans.text, "answer": ans})


# ---------------- вкладки ----------------
tab_chat, tab_quest, tab_src, tab_about = st.tabs(
    [f"💬 {t('tab_chat', lang)}", f"🧭 {t('tab_quest', lang)}", f"📚 {t('tab_sources', lang)}", f"ℹ️ {t('tab_about', lang)}"]
)

with tab_chat:
    if not ss.messages:
        st.caption(t("examples", lang))
        cols = st.columns(3)
        for col, q in zip(cols, t("example_qs", lang), strict=False):
            if col.button(q, use_container_width=True):
                ss.pending = q
    for m in ss.messages:
        with st.chat_message(m["role"], avatar="🕌" if m["role"] == "assistant" else None):
            if m["role"] == "assistant":
                render_answer(m["answer"])
            else:
                st.markdown(m["content"])
    q = st.chat_input(t("chat_placeholder", lang))
    q = q or ss.pending
    if q:
        ss.pending = None
        answer_question(q)

with tab_quest:
    quest = get_quest()
    qs = ss.quest
    st.subheader(quest["title"][lang])
    st.caption(quest["intro"][lang])
    score = 0
    for i, task in enumerate(quest["tasks"], 1):
        state = qs.get(task["id"])
        st.markdown(f"**{t('task', lang)} {i}/3.** {task['question'][lang]}")
        n_opt = len(task["options"][lang])
        order = [(j + i) % n_opt for j in range(n_opt)]  # правильный ответ не всегда первый
        choice = st.radio(
            task["question"][lang], order,
            format_func=lambda j, task=task: task["options"][lang][j],
            key=f"quest_{task['id']}_{lang}", index=None, label_visibility="collapsed",
            disabled=state is not None,
        )
        if state is None:
            if st.button(t("check", lang), key=f"check_{task['id']}", disabled=choice is None):
                qs[task["id"]] = choice
                st.rerun()
        else:
            ok = state == task["answer"]
            score += ok
            css = "quest-ok" if ok else "quest-bad"
            msg = t("correct", lang) if ok else t("wrong", lang)
            st.markdown(f'<div class="{css}"><b>{msg}</b> {html.escape(task["explain"][lang])}</div>', unsafe_allow_html=True)
            ev = task["evidence"]
            found = None
            for lg in [lang] + [x for x in config.LANGS if x != lang]:
                key = ev["contains"].get(lg, "").lower()
                found = next((c for c in retriever.chunks if c.source_id == ev["source"] and c.lang == lg
                              and key and key in c.text.lower()), None)
                if found:
                    break
            if found:
                pos = found.text.lower().find(key)
                st.markdown(f"**{t('evidence', lang)}:**")
                st.markdown(chunk_card(found, quotes=[found.text[pos:pos + 160]]), unsafe_allow_html=True)
        st.divider()
    if len(qs) == len(quest["tasks"]):
        st.success(f"{t('score', lang)}: {score}/3 — {t('quest_done', lang)}")
        if st.button(t("restart", lang)):
            ss.quest = {}
            for k in list(ss.keys()):
                if str(k).startswith("quest_"):
                    del ss[k]
            st.rerun()

with tab_src:
    st.caption(t("accessed", lang))
    ftype = st.multiselect(t("filter_type", lang), ["fact", "legend"], default=["fact", "legend"],
                           format_func=lambda x: t("type_" + x, lang))
    for src in sorted(sources.values(), key=lambda s: s.ref):
        chunks = [c for c in retriever.chunks if c.source_id == src.id]
        n_leg = sum(c.type == "legend" for c in chunks)
        with st.expander(f"[{src.ref}] {src.author} — {src.title_for(lang)}  ·  {len(chunks)} {t('fragments', lang)}"):
            links = " · ".join(f'<a href="{u}" target="_blank">{lg.upper()}</a>' for lg, u in src.url.items())
            st.markdown(f'<div class="small">{links} · {html.escape(src.license)} · {t("type_legend", lang)}: {n_leg}</div>',
                        unsafe_allow_html=True)
            show = [c for c in chunks if c.type in ftype and (c.lang == lang or not any(x.lang == lang for x in chunks))]
            for c in show:
                st.markdown(chunk_card(c), unsafe_allow_html=True)

with tab_about:
    about = {
        "ru": """**Mura AI** — многоязычный ИИ-гид по истории и культуре Казахстана. Каждый ответ опирается на конкретные фрагменты проверенных источников, которые можно открыть и прочитать.

**Как работает (RAG):**
1. **Смысловой поиск** — модель `multilingual-e5-small` + `FAISS` находит фрагменты, близкие по смыслу к вопросу, на любом из трёх языков.
2. **Объяснение** — языковая модель Claude формулирует ответ на выбранном языке, используя *только* найденные фрагменты; каждое утверждение привязано к дословной цитате (Citations API).
3. **Контроль** — если в базе нет сведений, Mura AI прямо говорит об этом; народные предания всегда помечаются отдельно от исторических сведений.

Тип материала (сведения / предание) задаётся при подготовке базы и сохраняется при смене языка. Смысл утверждений и качество перевода проверяет автор.""",
        "kk": """**Mura AI** — Қазақстан тарихы мен мәдениеті бойынша көптілді ЖИ-гид. Әр жауап тексерілген дереккөздердің нақты үзінділеріне сүйенеді, оларды ашып оқуға болады.

**Қалай жұмыс істейді (RAG):**
1. **Мағыналық іздеу** — `multilingual-e5-small` + `FAISS` сұраққа мағынасы жақын үзінділерді үш тілдің кез келгенінде табады.
2. **Түсіндіру** — Claude тілдік моделі тек табылған үзінділер негізінде таңдалған тілде жауап береді; әр тұжырым нақты дәйексөзге байланған.
3. **Бақылау** — дерекқорда мәлімет болмаса, Mura AI оны ашық айтады; халық аңыздары тарихи мәліметтерден бөлек белгіленеді.""",
        "en": """**Mura AI** is a multilingual AI guide to the history and culture of Kazakhstan. Every answer is grounded in specific fragments of verified sources that you can open and read.

**How it works (RAG):**
1. **Semantic search** — `multilingual-e5-small` + `FAISS` finds fragments close in meaning to the question, in any of the three languages.
2. **Explanation** — the Claude language model answers in the selected language using *only* the retrieved fragments; each claim is tied to a verbatim quote (Citations API).
3. **Control** — if the knowledge base has no information, Mura AI says so; folk legends are always labelled separately from historical information.""",
    }
    st.markdown(about[lang])
    st.caption("ITFest 2026 · History & Culture in Motion · Қалжан Даниал Бахытұлы")
