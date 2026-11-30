"""Общие элементы интерфейса: стили, карточки источников, вывод ответа и вердиктов проверки факта."""
from __future__ import annotations

import html
from dataclasses import dataclass

import streamlit as st

from app.corpus import Chunk, Source
from app.i18n import t
from app.llm import Answer
from app.verify import check_answer

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600;700&family=Noto+Serif:wght@600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stChatMessage { font-family: 'Noto Sans', sans-serif; }
.block-container { padding-top: 1.6rem; max-width: 1180px; }
/* --- главный экран --- */
.hero { background: linear-gradient(135deg, #1B3A3F 0%, #24555B 60%, #2E6B6B 100%); color: #F6F1E9;
        border-radius: 18px; padding: 28px 32px; margin-bottom: 18px; position: relative; overflow: hidden; }
.hero:after { content: ""; position: absolute; right: -60px; top: -60px; width: 260px; height: 260px; border-radius: 50%;
        background: radial-gradient(circle, rgba(244,200,120,.35), rgba(244,200,120,0) 70%); }
.hero h1 { font-family: 'Noto Serif', serif; font-size: 2.7rem; margin: 0; color: #F6F1E9; letter-spacing: .5px; }
.hero .tag { font-size: 1.1rem; opacity: .92; margin: 6px 0 14px 0; max-width: 760px; }
.hero .promise { font-size: .98rem; background: rgba(255,255,255,.1); display: inline-block; padding: 6px 12px; border-radius: 10px; }
.stats { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
.stat { background: rgba(255,255,255,.12); border-radius: 12px; padding: 8px 14px; min-width: 110px; }
.stat b { font-size: 1.35rem; display: block; color: #F4C878; }
.stat span { font-size: .8rem; opacity: .85; }
/* --- метки и карточки --- */
.badge { display:inline-block; padding: 2px 9px; border-radius: 999px; font-size: .76rem; font-weight: 600; margin-right: 6px; }
.badge-fact { background: #DCEFEE; color: #1F7A7A; }
.badge-legend { background: #F6E1D8; color: #A4502F; }
.badge-lang { background: #ECE7DD; color: #4A6468; }
.badge-tier1 { background: #1B3A3F; color: #F4C878; }
.badge-tier2 { background: #E4EEF0; color: #1B3A3F; }
.badge-tier3 { background: #EFEFEF; color: #555; }
.card { border: 1px solid #E3DCCF; border-left: 4px solid #1F7A7A; background: #FFFDF9; border-radius: 10px; padding: 12px 14px; margin: 8px 0; }
.card.legend { border-left-color: #B0583A; }
.card-title { font-weight: 600; color: #1B3A3F; margin: 6px 0 4px 0; }
.card-text { color: #2B3B3D; font-size: .92rem; line-height: 1.5; white-space: pre-wrap; max-height: 320px; overflow-y: auto; }
.card-text mark { background: #FBE8A6; padding: 0 2px; border-radius: 3px; }
.cite { color: #1F7A7A; font-weight: 700; font-size: .8em; vertical-align: super; margin-left: 1px; }
.small { color: #6B7F82; font-size: .82rem; }
.unverified { text-decoration: underline dotted #B0583A; text-underline-offset: 3px; }
.unverified-mark { color: #B0583A; font-size: .8em; vertical-align: super; cursor: help; }
.verify-ok { color: #1F7A7A; font-size: .85rem; margin-top: .3rem; }
.verify-warn { color: #A4502F; font-size: .85rem; margin-top: .3rem; }
/* --- вердикты проверки факта --- */
.verdict { display:inline-block; padding: 2px 10px; border-radius: 8px; font-weight: 700; font-size: .8rem; margin-right: 6px; }
.v-SUPPORTED { background: #DCEFEE; color: #136060; }
.v-CONTRADICTED { background: #F9D9D3; color: #9B2C1A; }
.v-LEGEND { background: #F6E1D8; color: #A4502F; }
.v-NOT_FOUND { background: #ECE7DD; color: #4A6468; }
.v-SUMMARY { background: #1B3A3F; color: #F4C878; }
/* --- игра и квест --- */
.game-card { background: #FFFDF9; border: 1px solid #E3DCCF; border-radius: 16px; padding: 26px; text-align: center;
             font-size: 1.25rem; font-family: 'Noto Serif', serif; color: #1B3A3F; margin: 10px 0 14px 0; }
.quest-ok { background:#DCEFEE; padding:10px 14px; border-radius:8px; color:#1B3A3F; }
.quest-bad { background:#F6E1D8; padding:10px 14px; border-radius:8px; color:#5A2A18; }
.place-img { width: 100%; border-radius: 10px; max-height: 220px; object-fit: cover; }
</style>
"""

VERDICT_TAGS = ("SUPPORTED", "CONTRADICTED", "LEGEND", "NOT_FOUND", "SUMMARY")


@dataclass
class Ctx:
    lang: str
    sources: dict[str, Source]


def type_badge(ctx: Ctx, c: Chunk) -> str:
    return f'<span class="badge badge-{c.type}">{t("type_" + c.type, ctx.lang)}</span>'


def tier_badge(ctx: Ctx, src: Source) -> str:
    return f'<span class="badge badge-tier{src.tier}">{t(f"tier{src.tier}", ctx.lang)}</span>'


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


def chunk_card(ctx: Ctx, c: Chunk, num: int | None = None, quotes: list[str] | None = None) -> str:
    src = ctx.sources[c.source_id]
    head = f"[{num}] " if num else ""
    sec = f" · {html.escape(c.section)}" if c.section and c.section != src.title_for(c.lang) else ""
    url = html.escape(src.url_for(c.lang), quote=True)
    return (
        f'<div class="card {c.type}">'
        f'{type_badge(ctx, c)}{tier_badge(ctx, src)}<span class="badge badge-lang">{c.lang.upper()}</span>'
        f'<div class="card-title">{head}{html.escape(src.author)} — {html.escape(src.title_for(c.lang))}{sec}</div>'
        f'<div class="card-text">{highlight(c.text, quotes or [])}</div>'
        f'<div class="small"><a href="{url}" target="_blank">{t("open_source", ctx.lang)} ↗</a> · {html.escape(src.license)}</div>'
        f"</div>"
    )


def decorate_verdicts(ctx: Ctx, text_html: str) -> str:
    for tag in VERDICT_TAGS:
        text_html = text_html.replace(f"[{tag}]", f'<span class="verdict v-{tag}">{t("v_" + tag, ctx.lang)}</span>')
    return text_html


def render_answer(ctx: Ctx, ans: Answer) -> None:
    lang = ctx.lang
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
            st.markdown(chunk_card(ctx, h.chunk, i), unsafe_allow_html=True)
        return
    if not ans.hits:
        st.markdown(t("no_answer", lang))
        return
    used = ans.used_hit_indices()
    num = {hi: n for n, hi in enumerate(used, 1)}
    checks = check_answer(ans.segments, ans.hits)
    parts = []
    for seg, chk in zip(ans.segments, checks, strict=True):
        body = decorate_verdicts(ctx, html.escape(seg.text).replace("\n", "  \n"))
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
    if ans.cached:
        st.caption(f"⚡ {t('from_cache', lang)}")
    if used:
        with st.expander(f"📎 {t('sources_used', lang)} ({len(used)})", expanded=True):
            for hi in used:
                quotes = [c.cited_text for s in ans.segments for c in s.citations if c.hit_index == hi]
                st.markdown(chunk_card(ctx, ans.hits[hi].chunk, num[hi], quotes), unsafe_allow_html=True)
    rest = [h for i, h in enumerate(ans.hits) if i not in used]
    if rest:
        with st.expander(f"🔎 {t('also_found', lang)} ({len(rest)})"):
            for h in rest:
                st.markdown(chunk_card(ctx, h.chunk), unsafe_allow_html=True)


def find_evidence(chunks: list[Chunk], source_id: str, contains: dict[str, str], lang: str, langs) -> tuple[Chunk, str] | None:
    """Подтверждающий фрагмент для игры/квеста: сначала на языке интерфейса, затем на других."""
    for lg in [lang] + [x for x in langs if x != lang]:
        key = (contains.get(lg) or "").lower()
        if not key:
            continue
        c = next((c for c in chunks if c.source_id == source_id and c.lang == lg and key in c.text.lower()), None)
        if c:
            pos = c.text.lower().find(key)
            return c, c.text[pos:pos + 180]
    return None
