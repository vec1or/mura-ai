"""Разделы приложения: проверка факта, игра «Миф или факт?», карта наследия, база наследия, квест."""
from __future__ import annotations

import html
import random

import pydeck as pdk
import streamlit as st
import yaml

from app import config
from app.geo import fmt_year, overlaps, places
from app.i18n import t
from app.llm import Answer, generate, offline_answer
from app.ui import Ctx, chunk_card, find_evidence, render_answer, tier_badge


def run_generation(ctx: Ctx, question: str, hits, cache, cache_key_topic: str | None, mode: str = "answer") -> Answer:
    """Общий путь: кэш → (нет ключа: офлайн) → Claude с потоковым выводом → сохранение в кэш."""
    cache_q = question if mode == "answer" else f"[{mode}] {question}"
    if not hits:
        return Answer([], [])
    cached = cache.get(cache_q, ctx.lang, cache_key_topic)
    if cached:
        return cached
    if not config.has_api_key():
        return offline_answer(hits)
    box = st.empty()
    buf: list[str] = []

    def on_text(d):
        buf.append(d)
        box.markdown("".join(buf) + " ▌")

    ans = generate(question, hits, ctx.sources, ctx.lang, on_text=on_text, mode=mode)
    box.empty()
    cache.put(cache_q, ctx.lang, cache_key_topic, ans)
    return ans


# ---------------- проверка факта ----------------
def factcheck_view(ctx: Ctx, retriever, cache):
    lang = ctx.lang
    st.markdown(f"#### 🔍 {t('tab_check', lang)}")
    st.caption(t("check_intro", lang))
    if st.button(f"✨ {t('check_example', lang)}", key="fc_example"):
        st.session_state[f"fc_text_{lang}"] = t("check_example_text", lang)
    text = st.text_area(t("check_placeholder", lang), key=f"fc_text_{lang}", height=110, max_chars=1500,
                        label_visibility="collapsed", placeholder=t("check_placeholder", lang))
    if st.button(t("check_btn", lang), type="primary", key="fc_run", disabled=not (text or "").strip()):
        claim = text.strip()
        with st.spinner(t("searching", lang)):
            hits = retriever.search(claim, lang=lang, k=8)
        if hits and not config.has_api_key():
            st.info(t("check_need_key", lang))
        ans = run_generation(ctx, claim, hits, cache, None, mode="factcheck")
        st.session_state["fc_last"] = (lang, ans)
    last = st.session_state.get("fc_last")
    if last and last[0] == lang:
        render_answer(ctx, last[1])


# ---------------- игра «Миф или факт?» ----------------
@st.cache_data
def load_myths():
    return yaml.safe_load((config.DATA_DIR / "myths.yaml").read_text(encoding="utf-8"))["items"]


def game_view(ctx: Ctx, chunks):
    lang = ctx.lang
    ss = st.session_state
    items = load_myths()
    if "g_order" not in ss:
        ss.g_order = random.sample(range(len(items)), len(items))
        ss.g_pos, ss.g_score, ss.g_streak, ss.g_answer = 0, 0, 0, None
    st.markdown(f"#### 🎲 {t('tab_game', lang)}")
    st.caption(t("game_intro", lang))
    if ss.g_pos >= len(items):
        st.success(t("g_done", lang).format(s=ss.g_score, n=len(items)))
        if st.button(t("restart", lang), key="g_restart"):
            del ss["g_order"]
            st.rerun()
        return
    item = items[ss.g_order[ss.g_pos]]
    c1, c2, c3 = st.columns(3)
    c1.metric(t("g_round", lang), f"{ss.g_pos + 1}/{len(items)}")
    c2.metric(t("score", lang), ss.g_score)
    c3.metric(t("g_streak", lang), f"🔥 {ss.g_streak}" if ss.g_streak >= 2 else ss.g_streak)
    st.markdown(f'<div class="game-card">«{html.escape(item["claim"][lang])}»</div>', unsafe_allow_html=True)
    if ss.g_answer is None:
        b1, b2, b3 = st.columns(3)
        for col, verdict in ((b1, "fact"), (b2, "myth"), (b3, "legend")):
            if col.button(t(f"g_{verdict}", lang), key=f"g_{verdict}_{ss.g_pos}", use_container_width=True):
                ss.g_answer = verdict
                ok = verdict == item["verdict"]
                ss.g_score += ok
                ss.g_streak = ss.g_streak + 1 if ok else 0
                st.rerun()
    else:
        ok = ss.g_answer == item["verdict"]
        css = "quest-ok" if ok else "quest-bad"
        head = t("correct", lang) if ok else t("wrong", lang)
        st.markdown(f'<div class="{css}"><b>{head}</b> {html.escape(item["explain"][lang])}</div>', unsafe_allow_html=True)
        ev = find_evidence(chunks, item["evidence"]["source"], item["evidence"]["contains"], lang, config.LANGS)
        if ev:
            st.markdown(f"**{t('evidence', lang)}:**")
            st.markdown(chunk_card(ctx, ev[0], quotes=[ev[1]]), unsafe_allow_html=True)
        if st.button(t("g_next", lang), type="primary", key=f"g_next_{ss.g_pos}"):
            ss.g_pos += 1
            ss.g_answer = None
            st.rerun()


# ---------------- карта наследия ----------------
TIER_COLOR = {1: [244, 200, 120, 230], 2: [31, 122, 122, 210], 3: [150, 150, 150, 200]}


def map_view(ctx: Ctx, retriever, cache):
    lang = ctx.lang
    st.markdown(f"#### 🗺️ {t('tab_map', lang)}")
    st.caption(t("map_intro", lang))
    pls = places(ctx.sources, lang)
    if not pls:
        st.info(t("no_answer", lang))
        return
    lo, hi = st.slider(t("map_years", lang), min_value=-1000, max_value=2000, value=(-1000, 2000), step=50,
                       format="%d", key="map_years")
    st.caption(f"{fmt_year(lo, lang)} — {fmt_year(hi, lang)}")
    shown = [p for p in pls if overlaps(p.period, lo, hi)]
    st.caption(f"{t('map_count', lang)}: {len(shown)} / {len(pls)}")
    data = [{"id": p.source_id, "name": p.title, "lat": p.lat, "lon": p.lon, "period": p.period_text,
             "region": p.region, "color": TIER_COLOR.get(p.tier, TIER_COLOR[2])} for p in shown]
    layer = pdk.Layer("ScatterplotLayer", data=data, id="sites", get_position="[lon, lat]", get_fill_color="color",
                      get_radius=9000, radius_min_pixels=5, radius_max_pixels=14, pickable=True, auto_highlight=True,
                      stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=1)
    deck = pdk.Deck(layers=[layer], initial_view_state=pdk.ViewState(latitude=46.5, longitude=67.5, zoom=4.1),
                    tooltip={"text": "{name}\n{region}\n{period}"}, map_style="light")
    event = st.pydeck_chart(deck, on_select="rerun", selection_mode="single-object", key="heritage_map",
                            use_container_width=True, height=470)
    picked = None
    try:
        objs = event.selection["objects"].get("sites", [])
        picked = objs[0]["id"] if objs else None
    except (AttributeError, KeyError, TypeError):
        picked = None
    names = {p.source_id: p.title for p in shown}
    options = sorted(names, key=lambda i: names[i])
    if picked and picked in names:
        st.session_state["map_pick"] = picked
    sel = st.selectbox(t("map_pick", lang), [None] + options, key="map_pick",
                       format_func=lambda i: "—" if i is None else names[i])
    if not sel:
        return
    p = next(x for x in shown if x.source_id == sel)
    src = ctx.sources[sel]
    col_img, col_txt = st.columns([1, 2])
    with col_img:
        if p.image:
            st.markdown(f'<img class="place-img" src="{html.escape(p.image, quote=True)}" alt="">', unsafe_allow_html=True)
            st.caption(t("photo_credit", lang))
    with col_txt:
        st.markdown(f"### {html.escape(p.title)}")
        st.markdown(tier_badge(ctx, src), unsafe_allow_html=True)
        st.markdown(f"**{t('region', lang)}:** {html.escape(p.region or '—')}  \n**{t('period', lang)}:** "
                    f"{html.escape(p.period_text or '—')}  \n**{t('type', lang)}:** {html.escape(p.type or '—')}")
        st.markdown(f'<a href="{html.escape(src.url_for(lang), quote=True)}" target="_blank">{t("open_source", lang)} ↗</a>',
                    unsafe_allow_html=True)
    if st.button(f"🕌 {t('map_ask', lang)}", type="primary", key=f"map_ask_{sel}"):
        q = t("map_q", lang).format(t=p.title)
        with st.spinner(t("searching", lang)):
            hits = retriever.search(q, lang=lang, source_ids={sel}, min_score=0.0, k=6)
        st.session_state["map_ans"] = (sel, lang, run_generation(ctx, q, hits, cache, f"src:{sel}"))
    last = st.session_state.get("map_ans")
    if last and last[0] == sel and last[1] == lang:
        render_answer(ctx, last[2])


# ---------------- база наследия ----------------
def database_view(ctx: Ctx, chunks):
    lang = ctx.lang
    st.markdown(f"#### 📚 {t('tab_db', lang)}")
    st.caption(t("accessed", lang))
    regions = sorted({(s.meta or {}).get("location", "").split(",")[0].strip() for s in ctx.sources.values()} - {""})
    c1, c2, c3 = st.columns([2, 2, 1])
    q = c1.text_input(t("db_search", lang), key="db_q")
    reg = c2.selectbox(t("db_region", lang), [None] + regions, format_func=lambda x: t("topic_all", lang) if x is None else x)
    tiers = c3.multiselect(t("db_tier", lang), [1, 2, 3], default=[1, 2, 3], format_func=lambda x: t(f"tier{x}", lang))
    ftype = st.multiselect(t("filter_type", lang), ["fact", "legend"], default=["fact", "legend"],
                           format_func=lambda x: t("type_" + x, lang))
    srcs = [s for s in sorted(ctx.sources.values(), key=lambda s: (s.tier, s.ref)) if s.tier in tiers
            and (not reg or (s.meta or {}).get("location", "").startswith(reg))
            and (not q or q.lower() in " ".join(s.title.values()).lower())]
    st.caption(f"{t('db_found', lang)}: {len(srcs)}")
    by_src: dict[str, list] = {}
    for c in chunks:
        by_src.setdefault(c.source_id, []).append(c)
    for src in srcs[:80]:
        cs = by_src.get(src.id, [])
        m = src.meta or {}
        label = f"{src.title_for(lang)}  ·  {m.get('period', '')}  ·  {len(cs)} {t('fragments', lang)}"
        with st.expander(label):
            links = " · ".join(f'<a href="{html.escape(u, quote=True)}" target="_blank">{lg.upper()}</a>' for lg, u in src.url.items())
            st.markdown(f'{tier_badge(ctx, src)} <span class="small">{html.escape(src.author)} · {links} · '
                        f'{html.escape(m.get("location", ""))}</span>', unsafe_allow_html=True)
            show = [c for c in cs if c.type in ftype and (c.lang == lang or not any(x.lang == lang for x in cs))]
            for c in show[:12]:
                st.markdown(chunk_card(ctx, c), unsafe_allow_html=True)


# ---------------- квест ----------------
@st.cache_data
def load_quest():
    return yaml.safe_load(config.QUEST_YAML.read_text(encoding="utf-8"))


def quest_view(ctx: Ctx, chunks):
    lang = ctx.lang
    ss = st.session_state
    ss.setdefault("quest", {})
    quest = load_quest()
    qs = ss.quest
    st.markdown(f"#### 🧭 {quest['title'][lang]}")
    st.caption(quest["intro"][lang])
    score = 0
    n = len(quest["tasks"])
    for i, task in enumerate(quest["tasks"], 1):
        state = qs.get(task["id"])
        st.markdown(f"**{t('task', lang)} {i}/{n}.** {task['question'][lang]}")
        n_opt = len(task["options"][lang])
        order = [(j + i) % n_opt for j in range(n_opt)]  # правильный ответ не всегда первый
        choice = st.radio(task["question"][lang], order, format_func=lambda j, task=task: task["options"][lang][j],
                          key=f"quest_{task['id']}_{lang}", index=None, label_visibility="collapsed",
                          disabled=state is not None)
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
            ev = find_evidence(chunks, task["evidence"]["source"], task["evidence"]["contains"], lang, config.LANGS)
            if ev:
                st.markdown(f"**{t('evidence', lang)}:**")
                st.markdown(chunk_card(ctx, ev[0], quotes=[ev[1]]), unsafe_allow_html=True)
        st.divider()
    if len(qs) == n:
        st.success(f"{t('score', lang)}: {score}/{n} — {t('quest_done', lang)}")
        if st.button(t("restart", lang), key="quest_restart"):
            ss.quest = {}
            for k in list(ss.keys()):
                if str(k).startswith("quest_"):
                    del ss[k]
            st.rerun()
