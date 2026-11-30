"""Mura AI — Streamlit-интерфейс. Запуск: streamlit run app/main.py"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st  # noqa: E402

from app import config  # noqa: E402
from app.cache import AnswerCache  # noqa: E402
from app.corpus import load_sources  # noqa: E402
from app.geo import places  # noqa: E402
from app.i18n import LANG_LABELS, t  # noqa: E402
from app.llm import Answer, generate, offline_answer  # noqa: E402
from app.retriever import Retriever  # noqa: E402
from app.ui import CSS, Ctx, render_answer  # noqa: E402
from app.views import database_view, factcheck_view, game_view, map_view, quest_view  # noqa: E402

st.set_page_config(page_title="Mura AI — heritage of Kazakhstan", page_icon="🕌", layout="wide")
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


# ---------------- состояние ----------------
ss = st.session_state
ss.setdefault("lang", "ru")
ss.setdefault("messages", [])  # [{"role", "content", "answer"}]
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
    lang = st.radio("🌐 Тіл · Язык · Language", options=list(LANG_LABELS), format_func=LANG_LABELS.get,
                    horizontal=True, key="lang")
    st.divider()
    if config.has_api_key():
        st.caption(f"🟢 {t('mode_llm', lang)}: `{config.LLM_MODEL}`")
    else:
        st.caption(f"🟡 {t('mode_offline', lang)}")
    if st.button(t("clear", lang), use_container_width=True):
        ss.messages = []
        st.rerun()
    st.caption("ITFest 2026 · History & Culture in Motion")

ctx = Ctx(lang, sources)

# ---------------- главный экран ----------------
n_places = len(places(sources, lang))
st.markdown(
    f"""<div class="hero"><h1>Mura AI</h1><div class="tag">{t('hero_tag', lang)}</div>
    <div class="promise">{t('hero_promise', lang)}</div>
    <div class="stats">
      <div class="stat"><b>{len(sources)}</b><span>{t('stat_sources', lang)}</span></div>
      <div class="stat"><b>{n_places}</b><span>{t('stat_places', lang)}</span></div>
      <div class="stat"><b>{len(retriever.chunks)}</b><span>{t('stat_fragments', lang)}</span></div>
      <div class="stat"><b>3</b><span>{t('stat_langs', lang)}</span></div>
    </div></div>""",
    unsafe_allow_html=True,
)


# ---------------- чат ----------------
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
            hits = retriever.search(retrieval_query(question), lang=lang)
        history = [{"role": m["role"], "content": m["content"]} for m in ss.messages[:-1] if m["content"]]
        # первый вопрос диалога: сначала кэш (мгновенно, бесплатно, работает и без сети)
        cached = cache.get(question, lang, None) if not history else None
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
                cache.put(question, lang, None, ans)
        render_answer(ctx, ans)
    ss.messages.append({"role": "assistant", "content": ans.text, "answer": ans})


tabs = st.tabs([f"💬 {t('tab_chat', lang)}", f"🔍 {t('tab_check', lang)}", f"🗺️ {t('tab_map', lang)}",
                f"🎲 {t('tab_game', lang)}", f"🧭 {t('tab_quest', lang)}", f"📚 {t('tab_db', lang)}",
                f"ℹ️ {t('tab_about', lang)}"])

with tabs[0]:
    if not ss.messages:
        st.caption(t("examples", lang))
        qs = t("example_qs", lang)
        cols = st.columns(len(qs))
        for col, q in zip(cols, qs, strict=True):
            if col.button(q, use_container_width=True):
                ss.pending = q
    for m in ss.messages:
        with st.chat_message(m["role"], avatar="🕌" if m["role"] == "assistant" else None):
            if m["role"] == "assistant":
                render_answer(ctx, m["answer"])
            else:
                st.markdown(m["content"])
    q = st.chat_input(t("chat_placeholder", lang))
    q = q or ss.pending
    if q:
        ss.pending = None
        answer_question(q)

with tabs[1]:
    factcheck_view(ctx, retriever, cache)
with tabs[2]:
    map_view(ctx, retriever, cache)
with tabs[3]:
    game_view(ctx, retriever.chunks)
with tabs[4]:
    quest_view(ctx, retriever.chunks)
with tabs[5]:
    database_view(ctx, retriever.chunks)

with tabs[6]:
    about = {
        "ru": """**Mura AI** — многоязычный ИИ-гид по историческому и культурному наследию Казахстана. Каждый ответ опирается на конкретные фрагменты проверенных источников, которые можно открыть и прочитать.

**Как работает (RAG):**
1. **Смысловой поиск** — `multilingual-e5-small` + `FAISS` и трёхъязычный словарь терминов находят фрагменты, близкие по смыслу к вопросу, на любом из трёх языков.
2. **Объяснение** — языковая модель Claude отвечает на выбранном языке, используя *только* найденные фрагменты; каждое утверждение привязано к дословной цитате (Citations API).
3. **Контроль** — даты и числа ответа автоматически сверяются с цитатами (⚠ — если не совпали); если в базе нет сведений, Mura AI прямо говорит об этом; народные предания всегда отделены от исторических сведений.

**Уровни надёжности источников:** 1 — ЮНЕСКО и международные организации; 2 — научные и музейные учреждения Казахстана (Институт археологии им. А. Х. Маргулана, музеи-заповедники); 3 — энциклопедии.

Тип материала (сведения / предание) задаётся при подготовке базы. Смысл утверждений и качество перевода проверяет автор.""",
        "kk": """**Mura AI** — Қазақстанның тарихи-мәдени мұрасы бойынша көптілді ЖИ-гид. Әр жауап тексерілген дереккөздердің нақты үзінділеріне сүйенеді.

**Қалай жұмыс істейді (RAG):**
1. **Мағыналық іздеу** — `multilingual-e5-small` + `FAISS` және үш тілді терминдер сөздігі үзінділерді үш тілдің кез келгенінде табады.
2. **Түсіндіру** — Claude тек табылған үзінділер негізінде жауап береді; әр тұжырым нақты дәйексөзге байланған.
3. **Бақылау** — жауаптағы күндер мен сандар дәйексөздермен автоматты түрде салыстырылады; дерекқорда мәлімет болмаса, Mura AI оны ашық айтады; аңыздар тарихи мәліметтерден бөлек белгіленеді.

**Дереккөздердің сенімділік деңгейі:** 1 — ЮНЕСКО; 2 — Қазақстанның ғылыми және музей мекемелері; 3 — энциклопедиялар.""",
        "en": """**Mura AI** is a multilingual AI guide to the historical and cultural heritage of Kazakhstan. Every answer is grounded in specific fragments of verified sources that you can open and read.

**How it works (RAG):**
1. **Semantic search** — `multilingual-e5-small` + `FAISS` plus a trilingual term glossary find relevant fragments in any of the three languages.
2. **Explanation** — the Claude language model answers using *only* the retrieved fragments; each claim is tied to a verbatim quote (Citations API).
3. **Control** — dates and numbers in the answer are automatically checked against the quotes (⚠ when they don't match); if the knowledge base has no information, Mura AI says so; folk legends are always labelled separately.

**Source reliability tiers:** 1 — UNESCO and international bodies; 2 — scholarly and museum institutions of Kazakhstan; 3 — encyclopedias.""",
    }
    st.markdown(about[lang])
    st.caption("ITFest 2026 · History & Culture in Motion · Қалжан Даниал Бахытұлы")
