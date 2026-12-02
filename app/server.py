"""Mura AI — веб-сервер (FastAPI) для нового интерфейса.

Запуск:  python -m uvicorn app.server:app --port 8000
Ядро (поиск, Claude, проверка цитат, кэш) — то же, что в Streamlit-версии.
"""
from __future__ import annotations

import json
import logging
import queue
import random
import re
import sqlite3
import threading
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import config, geo_i18n, leaderboard, limits
from app.cache import AnswerCache
from app.corpus import Chunk, load_sources
from app.geo import places
from app.lang import detect_lang
from app.llm import Answer, generate, offline_answer
from app.retriever import Hit, Retriever, search_claims
from app.verify import check_answer, numbers

log = logging.getLogger("mura.server")
STATIC = Path(__file__).resolve().parent.parent / "static"
MODES = {"answer", "factcheck"}

@asynccontextmanager
async def lifespan(_app):
    # прогрев в фоне: страница открывается сразу, модель поиска догружается параллельно
    threading.Thread(target=lambda: (retriever(), sources(), cache(), warm_evidence()), daemon=True).start()
    yield


app = FastAPI(title="Mura AI", docs_url=None, redoc_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------------- ресурсы (загружаются один раз) ----------------
_lock = threading.Lock()
_ret: list[Retriever] = []


def retriever() -> Retriever:
    """Модель поиска грузится один раз; параллельные первые запросы ждут одну загрузку, а не запускают свою."""
    if not _ret:
        with _lock:
            if not _ret:
                r = Retriever()
                r.search("warmup", k=1)
                _ret.append(r)
    return _ret[0]


@lru_cache(maxsize=1)
def n_fragments() -> int:
    con = sqlite3.connect(config.DB_PATH)
    try:
        return con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    finally:
        con.close()


@lru_cache(maxsize=1)
def sources():
    return load_sources()


@lru_cache(maxsize=1)
def cache() -> AnswerCache:
    return AnswerCache(retriever().chunks)


def _yaml(name: str):
    return yaml.safe_load((config.DATA_DIR / name).read_text(encoding="utf-8"))




# ---------------- сериализация ----------------
# Издатели и лицензии в подписях источников — на языке сайта. Имена авторов и названия цитируемых
# изданий остаются как в оригинале (библиографическая запись), переводятся только служебные слова.
_META = [
    ("UNESCO Intangible Cultural Heritage", {"ru": "Нематериальное культурное наследие ЮНЕСКО", "kk": "ЮНЕСКО материалдық емес мәдени мұрасы"}),
    ("UNESCO World Heritage Centre", {"ru": "Центр всемирного наследия ЮНЕСКО", "kk": "ЮНЕСКО Бүкіләлемдік мұра орталығы"}),
    ("Description CC-BY-SA IGO 3.0", {"ru": "Описание: CC-BY-SA IGO 3.0", "kk": "Сипаттама: CC-BY-SA IGO 3.0"}),
    ("Институт археологии им. А.Х. Маргулана",
     {"kk": "Ә.Х. Марғұлан атындағы Археология институты", "en": "A.Kh. Margulan Institute of Archaeology"}),
    ("Официальный сайт музея-заповедника", {"kk": "Музей-қорықтың ресми сайты", "en": "Official website of the museum-reserve"}),
    ("Авторы Википедии / Wikipedia contributors", {"ru": "Авторы Википедии", "kk": "Уикипедия авторлары", "en": "Wikipedia contributors"}),
    ("Музей-заповедник «Отырар» / Otyrar Museum-Reserve",
     {"ru": "Музей-заповедник «Отырар»", "kk": "«Отырар» музей-қорығы", "en": "Otyrar Museum-Reserve"}),
    ("; изд.: ", {"kk": "; басылым: ", "en": "; publ.: "}),
    ("По изданию: ", {"kk": "Басылым бойынша: ", "en": "Edition: "}),
]
_INSCRIBED = re.compile(r"UNESCO, Representative List of the Intangible Cultural Heritage of Humanity \(inscribed (\d{4})\)")


def meta_text(text: str | None, lang: str, author: bool = False) -> str | None:
    if not text:
        return text
    for src, tr in _META:
        if src in text and lang in tr:
            text = text.replace(src, tr[lang])
    if lang == "ru":
        text = _INSCRIBED.sub(r"ЮНЕСКО, Репрезентативный список нематериального культурного наследия человечества (включено в \1 г.)", text)
    elif lang == "kk":
        text = _INSCRIBED.sub(r"ЮНЕСКО, Адамзаттың материалдық емес мәдени мұрасының репрезентативтік тізімі (\1 жылы енгізілген)", text)
    # «К. М. Байпаков / K. M. Baipakov» — одно имя на двух языках: на английском — латиницей, иначе — кириллицей
    if author and " / " in text and "/" not in text.replace(" / ", "", 1):
        left, right = text.split(" / ", 1)
        tail = right.split(", ", 1)
        if len(tail) == 2:
            text = (tail[0] if lang == "en" else left) + ", " + tail[1]
        else:
            text = right if lang == "en" else left
    return text


def source_card(c: Chunk, lang: str, n: int | None = None, quotes: list[str] | None = None) -> dict:
    s = sources()[c.source_id]
    # заголовок — на языке сайта, если у издателя есть официальное название на нём; у независимых
    # статей (Википедия: kk/ru/en — разные тексты) — название именно той статьи, откуда фрагмент
    own = (s.meta or {}).get("independent_langs") or lang not in s.title
    return {
        "n": n, "source_id": s.id, "title": s.title_for(c.lang) if own else s.title[lang],
        "author": meta_text(s.author, lang, author=True), "tier": s.tier,
        "type": c.type, "lang": c.lang, "url": s.url_for(c.lang), "license": meta_text(s.license, lang), "section": c.section,
        "text": c.text, "quotes": [q for q in (quotes or []) if q and q.strip()],
        "region": (s.meta or {}).get("location", ""), "period": (s.meta or {}).get("period", ""),
        "video": videos().get(s.id, {}).get("youtube"),
        "has_place": (s.meta or {}).get("lat") not in (None, ""),
        "parallel": parallel_for(c, lang, quotes),
    }


def parallel_for(c: Chunk, lang: str, quotes: list[str] | None) -> dict | None:
    """Цитата из фрагмента на другом языке → та же фраза из этой же статьи на языке сайта (перевод издателя)."""
    q = next((x for x in (quotes or []) if x and x.strip()), None)
    if not q or c.lang == lang or not _ret:
        return None
    text = retriever().parallel(q, c.source_id, lang)
    if text:
        # «Весь фрагмент» — тот же абзац в издательской версии на языке сайта, с подсвеченной фразой
        full = retriever().passage_with(text, c.source_id, lang)
        return {"lang": lang, "text": text, "full": full, "full_hl": [text] if full else []}
    # официальной версии на языке сайта нет — перевод Mura AI (data/translations.json): цитата и весь фрагмент
    mt = translate_quote(c.source_id, q, lang, c.lang, c.text)
    if not mt:
        return None
    full = translate_text(c.source_id, c.text, lang, c.lang)
    hl = [x for x in (translate_quote(c.source_id, qq, lang, c.lang, c.text) for qq in (quotes or []) if qq and qq.strip()) if x]
    return {"lang": lang, "text": mt, "mt": True, "full": full, "full_hl": hl}


@lru_cache(maxsize=1)
def _translations() -> dict:
    p = config.DATA_DIR / "translations.json"
    return json.loads(p.read_text(encoding="utf-8")).get("sources", {}) if p.exists() else {}


def _norm(s: str) -> str:
    return " ".join(s.split()).lower()


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])\s+", text) if s.strip()]


def translate_quote(source_id: str, quote: str, lang: str, src: str = "en", context: str | None = None) -> str | None:
    """Перевод цитаты по предложениям: берутся предложения источника, которые цитата затрагивает.

    С context (текст фрагмента) предложения выбираются по месту цитаты во фрагменте — точно,
    без ложных совпадений коротких обрывков вроде «1723 г.»."""
    rows = _translations().get(source_id)
    if not rows or lang == src or not rows[0].get(lang) or not rows[0].get(src):
        return None
    qn = _norm(quote)
    if context:
        by = {_norm(r[src]): r[lang] for r in rows}
        sents = [_norm(s) for s in _sentences(context)]
        start = " ".join(sents).find(qn)
        if start >= 0:
            out, pos = [], 0
            for s in sents:
                if pos < start + len(qn) and start < pos + len(s):
                    if s not in by:
                        out = []
                        break
                    out.append(by[s])
                pos += len(s) + 1
            if out:
                return " ".join(out)
    hit = [r[lang] for r in rows if len(o := _norm(r[src])) >= 15 and (qn in o or o in qn or o[:60] in qn or qn[:60] in o)]
    return " ".join(hit) or None


def translate_text(source_id: str, text: str, lang: str, src: str) -> str | None:
    """Весь фрагмент — предложение за предложением; если хоть одного перевода нет — None (не смешиваем языки)."""
    rows = _translations().get(source_id)
    if not rows or lang == src or not rows[0].get(lang) or not rows[0].get(src):
        return None
    by = {_norm(r[src]): r[lang] for r in rows}
    out = []
    for sent in _sentences(text):
        t = by.get(_norm(sent))
        if t is None:
            return None
        out.append(t)
    return " ".join(out) or None


@lru_cache(maxsize=1)
def videos() -> dict:
    return (_yaml("videos.yaml") or {}).get("videos", {})


def video_for(source_ids: list[str]) -> dict | None:
    """Официальное видео ЮНЕСКО к первому источнику ответа, у которого оно есть."""
    for sid in source_ids:
        v = videos().get(sid)
        if v:
            return {**v, "source_id": sid, "title": sources()[sid].title_for("en") if sid in sources() else ""}
    return None


def answer_json(ans: Answer, lang: str, ignore_numbers: set[str] | frozenset = frozenset()) -> dict:
    out = {"error": ans.error, "offline": ans.offline, "cached": ans.cached, "truncated": ans.truncated,
           "segments": [], "evidence": [], "related": [],
           "video": None}
    if ans.offline or ans.error or not ans.segments:
        out["related"] = [source_card(h.chunk, lang) for h in ans.hits[:4]]
        out["no_answer"] = not ans.hits
        out["video"] = video_for([h.chunk.source_id for h in ans.hits[:2]])
        return out
    used = ans.used_hit_indices()
    num = {hi: n for n, hi in enumerate(used, 1)}
    # видео — только от источников, на которые ответ действительно ссылается
    out["video"] = video_for([ans.hits[i].chunk.source_id for i in used])
    checks = check_answer(ans.segments, ans.hits, ignore_numbers)
    for seg, chk in zip(ans.segments, checks, strict=True):
        out["segments"].append({
            "text": seg.text,
            "cites": sorted({num[c.hit_index] for c in seg.citations}),
            "ok": chk.ok, "unmatched": sorted(chk.unmatched),
        })
    for hi in used:
        quotes = [c.cited_text for s in ans.segments for c in s.citations if c.hit_index == hi]
        out["evidence"].append(source_card(ans.hits[hi].chunk, lang, num[hi], quotes))
    out["related"] = [source_card(h.chunk, lang) for i, h in enumerate(ans.hits) if i not in used][:3]
    # «Узнать больше»: другие источники из выдачи (не процитированные) — переход к соседней теме без выдумок
    cited = {ans.hits[i].chunk.source_id for i in used}
    more, seen = [], set()
    for h in ans.hits:
        sid = h.chunk.source_id
        if sid in cited or sid in seen or sid not in sources():
            continue
        seen.add(sid)
        more.append({"source_id": sid, "title": sources()[sid].title_for(lang), "tier": sources()[sid].tier})
    out["more"] = more[:3]
    out["verify"] = {"facts": sum(c.has_facts for c in checks), "bad": sum(not c.ok for c in checks)}
    return out


# ---------------- API ----------------
class AskIn(BaseModel):
    q: str = Field(min_length=1, max_length=1500)
    lang: str = "ru"
    mode: str = "answer"
    history: list[dict] = Field(default_factory=list, max_length=8)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # браузеры запрашивают /favicon.ico напрямую — отдаём знак Mura AI вместо 404
    return FileResponse(STATIC / "mark.svg", media_type="image/svg+xml")


@app.get("/api/health")
def health():
    ready = bool(_ret)
    return {"ready": ready, "llm": config.has_api_key(), "model": config.LLM_MODEL}


@app.get("/api/meta")
def meta(lang: str = "ru"):
    lang = lang if lang in config.LANGS else "ru"
    src = sources()
    return {
        "stats": {"sources": len(src), "fragments": n_fragments(), "places": len(places(src, lang)),
                  "unesco": sum(1 for s in src.values() if s.tier == 1)},
        "collections": _yaml("collections.yaml")["collections"],
        "llm": config.has_api_key(),
    }


@app.get("/api/didyouknow")
def did_you_know(lang: str = "ru"):
    """Карточка «А вы знали?» — только подтверждённые факты из игры, с источником."""
    items = [i for i in _yaml("myths.yaml")["items"] if i["verdict"] == "fact"]
    it = random.choice(items)
    return {"text": it["claim"].get(lang) or it["claim"]["ru"], "explain": it["explain"].get(lang, ""),
            "source": sources()[it["evidence"]["source"]].title_for(lang)}


def prepare(q: str, ui: str, mode: str) -> tuple[str, list, str]:
    """Язык ответа, найденные фрагменты и ключ кэша — одинаково для сервера и scripts/warm_cache.py."""
    # отвечаем на языке вопроса (спросили по-русски на казахском сайте — ответ и доказательства по-русски)
    lang = detect_lang(q, ui)
    r = retriever()
    hits = search_claims(r, q, lang) if mode == "factcheck" else r.search(q, lang=lang, k=6)
    # доказательства — на языке вопроса: фрагмент из версии той же статьи на этом языке, если она есть
    hits = r.localize(hits, lang)
    # вопрос о спорной теме: добавляем фрагменты-доказательства всех версий спора (проверенные цитаты) —
    # модель видит, что источники расходятся, а не судит по одной версии («1465 — противоречит, ведь 1458»)
    have = {h.chunk.id for h in hits}
    spots = set(matching_disputes(q))
    extra = [v["evidence"] for d in disputes() if d["id"] in spots for v in d["versions"]]
    # реестр тезисов: если поиск не нашёл ни одной подтверждающей цитаты тезиса по теме вопроса,
    # добавляем проверенные цитаты «поддерживает / оспаривает» (только режим ответа: у проверки текста свой поиск)
    if mode == "answer":
        for c in claims():
            if not (c.get("triggers") and triggers_match(c["triggers"], q)):
                continue
            sup = [dispute_chunk(ev, lang) for ev in c["evidence"] if ev["role"] == "supports"]
            if not any(x is not None and x.id in have for x in sup):
                extra += [ev for ev in c["evidence"] if ev["role"] in ("supports", "contests")]
    for ev in extra:
        c = dispute_chunk(ev, lang)
        if c is not None and c.id not in have:
            have.add(c.id)
            hits.append(Hit(c, 0.0))
    return lang, hits, (q if mode == "answer" else f"[{mode}] {q}")


def dispute_chunk(ev: dict, lang: str):
    """Фрагмент с фразой-доказательством версии спора: сначала на языке вопроса, затем на других."""
    r = retriever()
    keys = ev["contains"]
    for lg in [lang] + [x for x in config.LANGS if x != lang]:
        key = (keys.get(lg) or "").lower()
        if not key:
            continue
        for i in r._by_src.get(ev["source"], []):
            c = r.chunks[i]
            if c.lang == lg and key in c.text.lower():
                return c
    return None


@app.post("/api/ask")
def ask(body: AskIn, request: Request):
    ui = body.lang if body.lang in config.LANGS else "ru"
    mode = body.mode if body.mode in MODES else "answer"
    q = body.q.strip()
    history = [{"role": h.get("role"), "content": str(h.get("content", ""))[:4000]}
               for h in body.history if h.get("role") in ("user", "assistant") and h.get("content")]
    if mode == "factcheck":
        history = []
    lang, hits, cache_q = prepare(q, ui, mode)
    spots = set(matching_disputes(q))

    def stream():
        def line(obj):
            return json.dumps(obj, ensure_ascii=False) + "\n"

        def final(ans):
            # ответ, карточки и параллельная фраза — на языке вопроса; подписи интерфейса — на языке сайта
            ignore = numbers(q) if mode == "factcheck" else frozenset()
            return line({"type": "final", "answer": {**answer_json(ans, lang, ignore), "lang": lang,
                                                      "disputes": [dispute_json(d, lang) for d in disputes() if d["id"] in spots]}})

        if not hits:
            yield final(Answer([], []))
            return
        cached = cache().get(cache_q, lang, None) if not history else None
        if cached:
            yield final(cached)
            return
        if not config.has_api_key():
            yield final(offline_answer(hits))
            return
        # защита баланса: лимит новых (платных) вопросов на посетителя и на сайт за сутки
        reason = limits.allow(request.client.host if request.client else "?")
        if reason:
            lim = offline_answer(hits)
            lim.error = f"limit_{reason}"
            yield final(lim)
            return
        yield line({"type": "sources", "count": len(hits)})
        qu: queue.Queue = queue.Queue()
        result: dict = {}

        def work():
            try:
                result["ans"] = generate(q, hits, sources(), lang, history=history,
                                         on_text=lambda d: qu.put(("delta", d)), mode=mode)
            except Exception:  # noqa: BLE001 — внутренние детали только в лог
                log.exception("generation failed")
            finally:
                # сигнал завершения отправляется всегда, иначе поток ответа ждал бы вечно
                result.setdefault("ans", Answer([], hits, error="unexpected"))
                qu.put(("done", None))

        threading.Thread(target=work, daemon=True).start()
        while True:
            try:
                kind, payload = qu.get(timeout=150)  # страховка сверх таймаута API (60 с × повторы)
            except queue.Empty:
                result.setdefault("ans", Answer([], hits, error="timeout"))
                break
            if kind == "delta":
                yield line({"type": "delta", "text": payload})
            else:
                break
        ans = result["ans"]
        if not history:
            cache().put(cache_q, lang, None, ans)
        yield final(ans)

    return StreamingResponse(stream(), media_type="application/x-ndjson")


def warm_evidence() -> None:
    """Заранее готовит доказательства споров, игры и квеста на всех языках — первый клик тоже мгновенный."""
    try:
        items = [v["evidence"] for d in disputes() for v in d["versions"]]
        items += [it["evidence"] for it in _yaml("myths.yaml")["items"]] + [t["evidence"] for t in _yaml("quest.yaml")["tasks"]]
        for ev in items:
            for lg in config.LANGS:
                evidence_card(ev, lg)
    except Exception:  # noqa: BLE001 — прогрев необязателен
        log.exception("evidence warm-up failed")


# ---------------- термины: подсказки с цитатами из источников ----------------
@lru_cache(maxsize=1)
def terms() -> list[dict]:
    return _yaml("terms.yaml")["terms"]


def term_regex(term: dict, lang: str | None = None):
    """Слово, начинающееся с одной из основ термина (на языке lang или на всех), кроме слов из exclude."""
    import re
    forms = term["forms"].get(lang, []) if lang else [f for fs in term["forms"].values() for f in fs]
    if not forms:
        return None
    excl = "".join(rf"(?!{re.escape(x)})" for x in term.get("exclude", []))
    alt = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
    return re.compile(rf"(?<!\w){excl}(?:{alt})[\w-]*", re.IGNORECASE)


@lru_cache(maxsize=512)
def term_quotes(tid: str, lang: str, n: int = 2) -> tuple:
    """До n дословных предложений с термином из разных источников: сначала предложения-определения
    («Кесене – …»), затем по надёжности (ЮНЕСКО, научные/музейные), затем — где термин ближе к началу."""
    import re
    term = next((t for t in terms() if t["id"] == tid), None)
    rx = term and term_regex(term, lang)
    if not rx:
        return ()
    best: dict[str, tuple] = {}
    for c in retriever().chunks:
        if c.lang != lang or (c.type == "legend" and tid != "legend"):
            continue
        for sent in re.split(r"(?<=[.!?…])\s+", c.text):
            m = rx.search(sent)
            if not m or not 50 <= len(sent) <= 280:
                continue
            # предложение-определение («Кесене – …», «Aitys is a …», «Жырау — это …») — первым
            defin = m.start() < 3 and re.match(r"\s*(?:\([^)]*\)\s*)?(?:[–—-]|is |are |was |were |это |—)", sent[m.end():]) is not None
            key = (not defin, sources()[c.source_id].tier, m.start() / len(sent), abs(len(sent) - 150))
            if c.source_id not in best or key < best[c.source_id][0]:
                best[c.source_id] = (key, sent.strip(), c)
    out = []
    for _, sent, c in sorted(best.values(), key=lambda x: x[0])[:n]:
        src = sources()[c.source_id]
        out.append({"text": sent, "source_id": src.id, "title": src.title_for(c.lang), "author": src.author,
                    "tier": src.tier, "lang": c.lang, "url": src.url_for(c.lang)})
    return tuple(out)


@app.get("/api/terms")
def api_terms():
    """Список терминов для подсветки: основы на всех языках (текст ответа и цитат бывает на разных языках)."""
    return [{"id": t["id"], "forms": [f for fs in t["forms"].values() for f in fs], "exclude": t.get("exclude", [])}
            for t in terms()]


@app.get("/api/term/{tid}")
def api_term(tid: str, lang: str = "ru"):
    lang = lang if lang in config.LANGS else "ru"
    term = next((t for t in terms() if t["id"] == tid), None)
    if term is None:
        raise HTTPException(404)
    quotes = list(term_quotes(tid, lang))
    if not quotes:  # на языке сайта цитаты нет — берём на другом (язык помечен в карточке)
        quotes = next((list(q) for lg in config.LANGS if lg != lang and (q := term_quotes(tid, lg, 1))), [])
    return {"id": tid, "names": term["name"], "quotes": quotes}


# ---------------- библиотека источников (прозрачность базы) ----------------
@app.get("/api/sources")
def api_sources(lang: str = "ru"):
    """Все документы, по которым отвечает Mura: уровень надёжности, автор, лицензия, языки, число фрагментов."""
    lang = lang if lang in config.LANGS else "ru"
    con = sqlite3.connect(config.DB_PATH)
    try:
        rows = con.execute("SELECT source_id, lang, COUNT(*) FROM chunks GROUP BY source_id, lang").fetchall()
    finally:
        con.close()
    langs: dict[str, dict[str, int]] = {}
    for sid, lg, n in rows:
        langs.setdefault(sid, {})[lg] = n
    out = []
    for s in sources().values():
        # поиск по библиотеке — по названиям на всех языках («Taraz» находит «Тараз» на русском сайте)
        names = " ".join(dict.fromkeys(s.title_for(lg) for lg in config.LANGS))
        out.append({"id": s.id, "title": s.title_for(lang), "names": names,
                    "author": meta_text(s.author, lang, author=True), "tier": s.tier, "license": meta_text(s.license, lang),
                    "url": s.url_for(lang), "langs": sorted(langs.get(s.id, {})), "fragments": sum(langs.get(s.id, {}).values()),
                    "has_place": (s.meta or {}).get("lat") not in (None, "")})
    out.sort(key=lambda x: (x["tier"], x["title"]))
    return out


# ---------------- спорные точки ----------------
@lru_cache(maxsize=1)
def disputes() -> list[dict]:
    return _yaml("disputes.yaml")["items"]


def triggers_match(groups: list[list[str]], q: str) -> bool:
    low = q.lower()
    return all(any(w in low for w in g) for g in groups)


# ---------------- реестр тезисов (data/claims.yaml): подсказки поиску ----------------
@lru_cache(maxsize=1)
def _claims_yaml() -> dict:
    return _yaml("claims.yaml")


def claims() -> list[dict]:
    return _claims_yaml()["claims"]


def matching_disputes(q: str) -> list[str]:
    """Спорные точки, о которых спрашивают: в вопросе есть основа из каждой группы триггеров."""
    low = q.lower()
    return [d["id"] for d in disputes() if all(any(w in low for w in group) for group in d["triggers"])]


def dispute_json(d: dict, lang: str) -> dict:
    return {"id": d["id"], "kind": d["kind"], "title": d["title"][lang], "note": d["note"][lang],
            "versions": [{"label": v["label"][lang], "evidence": evidence_card(v["evidence"], lang)} for v in d["versions"]]}


DISPUTES_N = 5  # на главной за раз; при каждом заходе / «Показать другие» — сначала невиденные


@app.get("/api/disputes")
def api_disputes(lang: str = "ru", exclude: str = "", ids: str = "", n: int = 0):
    lang = lang if lang in config.LANGS else "ru"
    items = disputes() if n <= 0 and not exclude and not ids else pick(disputes(), n or DISPUTES_N, exclude, ids)
    return [dispute_json(d, lang) for d in items]


# ---------------- маршруты событий на карте ----------------
@app.get("/api/routes")
def api_routes(lang: str = "ru"):
    """Цепочки событий: координаты и названия — из карточек источников, спорные даты — из disputes.yaml."""
    lang = lang if lang in config.LANGS else "ru"
    by_id = {d["id"]: d for d in disputes()}
    out = []
    for r in _yaml("routes.yaml")["routes"]:
        stops = []
        for n, st in enumerate(r["stops"], 1):
            s = sources().get(st["source"])
            meta = (s.meta or {}) if s else {}
            if not s or meta.get("lat") in (None, "") or meta.get("lon") in (None, ""):
                continue  # без источника с координатами точку не рисуем
            stops.append({"n": n, "lat": float(meta["lat"]), "lon": float(meta["lon"]), "source_id": s.id,
                          "title": s.title_for(lang), "url": s.url_for(lang), "date": st["date"][lang], "what": st["what"][lang],
                          "disputes": [by_id[d]["title"][lang] for d in st["disputes"] if d in by_id]})
        short = (r.get("short") or {}).get(lang) or r["title"][lang].split(":")[0]
        out.append({"id": r["id"], "title": r["title"][lang], "short": short, "stops": stops, "line": r.get("line", True),
                    "order": r.get("order", "way")})
    return out


# ---------------- соревнование: таблица лидеров ----------------
GAMES = {"myth", "quest"}


class ScoreIn(BaseModel):
    game: str
    name: str = Field(min_length=1, max_length=24)
    score: int = Field(ge=0, le=100)
    total: int = Field(ge=1, le=100)
    seconds: int = Field(ge=0, le=36000)


def game_size(game: str) -> int:
    """Сколько вопросов в одном прохождении (результат в таблицу принимается только с этим числом)."""
    if game == "myth":
        return min(GAME_N, len(_yaml("myths.yaml")["items"]))
    return min(QUEST_N, len(_yaml("quest.yaml")["tasks"]))


@app.post("/api/score")
def api_score(body: ScoreIn):
    name = " ".join("".join(ch for ch in body.name if ch.isprintable()).split())[:24]
    # результат должен соответствовать настоящей игре: столько вопросов, сколько в ней есть
    if body.game not in GAMES or not name or body.total != game_size(body.game) or body.score > body.total:
        raise HTTPException(422)
    rank = leaderboard.add(body.game, name, body.score, body.total, body.seconds)
    return {"rank": rank, "top": leaderboard.top(body.game)}


@app.get("/api/leaderboard")
def api_leaderboard(game: str = "myth"):
    if game not in GAMES:
        raise HTTPException(404)
    return leaderboard.top(game)


@app.get("/api/places")
def api_places(lang: str = "ru"):
    lang = lang if lang in config.LANGS else "ru"
    return [{"id": p.source_id, "title": p.title, "lat": p.lat, "lon": p.lon, "period": p.period,
             "period_text": p.period_text, "region": geo_i18n.region(p.region, lang), "type": geo_i18n.mtype(p.type, lang),
             "image": p.image, "tier": p.tier,
             "url": sources()[p.source_id].url_for(lang)} for p in places(sources(), lang)]


@app.get("/api/place/{source_id}")
def api_place(source_id: str, request: Request, lang: str = "ru"):
    """Рассказ о памятнике — ответ только по его собственному источнику."""
    lang = lang if lang in config.LANGS else "ru"
    if source_id not in sources():
        raise HTTPException(404)
    s = sources()[source_id]
    q = {"kk": "«{t}» туралы айтып беріңізші: бұл не, қай кезең, неге маңызды?",
         "ru": "Расскажи о памятнике «{t}»: что это, какой период и чем он важен?",
         "en": "Tell me about “{t}”: what is it, which period, and why does it matter?"}[lang].format(t=s.title_for(lang))
    hits = retriever().localize(retriever().search(q, lang=lang, source_ids={source_id}, min_score=0.0, k=6), lang)
    key = f"[place:{source_id}] {q}"
    ans = cache().get(key, lang, None)
    if not ans:
        reason = limits.allow(request.client.host if request.client else "?") if config.has_api_key() else None
        if config.has_api_key() and not reason:
            ans = generate(q, hits, sources(), lang)
        else:
            ans = offline_answer(hits)
            if reason:
                ans.error = f"limit_{reason}"
        cache().put(key, lang, None, ans)
    return answer_json(ans, lang)


def evidence_card(ev: dict, lang: str) -> dict | None:
    """Подтверждающий фрагмент для игры/квеста/споров. Данные не меняются во время работы — результат кэшируется
    (иначе каждый клик «Показать другие» заново перебирал фрагменты и запускал модель для параллельной фразы)."""
    return _evidence_card(ev["source"], tuple(sorted(ev["contains"].items())), lang)


@lru_cache(maxsize=2048)
def _evidence_card(source: str, contains: tuple, lang: str) -> dict | None:
    r = retriever()
    chunks = [r.chunks[i] for i in r._by_src.get(source, [])]  # только фрагменты нужного источника
    keys = dict(contains)
    for lg in [lang] + [x for x in config.LANGS if x != lang]:
        key = (keys.get(lg) or "").lower()
        c = next((c for c in chunks if key and c.lang == lg and key in c.text.lower()), None)
        if c:
            pos = c.text.lower().find(key)
            # цитата — с начала предложения (не дальше 150 символов назад), чтобы не начиналась с полуслова
            lo = max(0, pos - 150)
            start = max(c.text.rfind(". ", lo, pos), c.text.rfind("\n", lo, pos))
            start = start + 1 if start >= 0 else (0 if pos <= 150 else pos)
            while start < pos and c.text[start] in " .\n":
                start += 1
            return source_card(c, lang, quotes=[c.text[start:max(pos + 180, start + 320)]])
    return None


GAME_N, QUEST_N = 8, 5  # вопросов за одно прохождение (пул больше — при новом прохождении другие вопросы)


def pick(pool: list[dict], n: int, exclude: str, ids: str) -> list[dict]:
    """ids — точный набор (смена языка посреди игры); иначе сначала ещё не виденные (exclude), затем остальные."""
    by_id = {it["id"]: it for it in pool}
    if ids:
        return [by_id[i] for i in ids.split(",") if i in by_id]
    # exclude — уже виденные, от давних к недавним: добираем самыми давними, чтобы не повторить прошлый раунд
    seen = exclude.split(",") if exclude else []
    fresh = [it for it in pool if it["id"] not in seen]
    old = sorted((it for it in pool if it["id"] in seen), key=lambda it: seen.index(it["id"]))
    random.shuffle(fresh)
    return (fresh + old)[:n]


@app.get("/api/game")
def api_game(lang: str = "ru", exclude: str = "", ids: str = ""):
    lang = lang if lang in config.LANGS else "ru"
    items = pick(_yaml("myths.yaml")["items"], GAME_N, exclude, ids)
    return [{"id": it["id"], "claim": it["claim"][lang], "verdict": it["verdict"], "explain": it["explain"][lang],
             "evidence": evidence_card(it["evidence"], lang)} for it in items]


@app.get("/api/quest")
def api_quest(lang: str = "ru", exclude: str = "", ids: str = ""):
    lang = lang if lang in config.LANGS else "ru"
    q = _yaml("quest.yaml")
    chosen = pick(q["tasks"], QUEST_N, exclude, ids)
    # порядок — как в квесте (по хронологии пула), а не случайный
    order_in_pool = {t["id"]: k for k, t in enumerate(q["tasks"])}
    chosen.sort(key=lambda t: order_in_pool[t["id"]])
    tasks = []
    for i, t in enumerate(chosen):
        n = len(t["options"][lang])
        order = [(j + i) % n for j in range(n)]  # правильный ответ не всегда первый
        tasks.append({"id": t["id"], "question": t["question"][lang], "options": [t["options"][lang][j] for j in order],
                      "answer": order.index(t["answer"]), "explain": t["explain"][lang],
                      "evidence": evidence_card(t["evidence"], lang)})
    return {"title": q["title"][lang], "intro": q["intro"][lang], "tasks": tasks}
