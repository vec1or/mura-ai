"""API веб-сервера с подменой Claude: без сети и затрат. Кэш ответов — во временной папке."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import cache as cache_mod
from app import server
from app.llm import Answer, Citation, Segment


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    path = tmp_path_factory.mktemp("cache") / "answers.json"
    server.cache.cache_clear()
    orig = cache_mod.AnswerCache.__init__.__defaults__
    cache_mod.AnswerCache.__init__.__defaults__ = (path,)  # кэш тестов не трогает настоящий data/cache
    with TestClient(server.app) as c:
        yield c
    cache_mod.AnswerCache.__init__.__defaults__ = orig
    server.cache.cache_clear()


def fake_generate(calls):
    def gen(q, hits, sources, lang, history=None, on_text=None, mode="answer"):
        calls.append({"q": q, "n_hits": len(hits), "mode": mode, "history": history, "lang": lang})
        if on_text:
            on_text("Мавзолей ")
            on_text("строили по приказу Тимура.")
        return Answer([Segment("Мавзолей строили по приказу Тимура в 1389–1405 годах.", [Citation(0, hits[0].chunk.text[:40])])],
                      hits, model="fake")
    return gen


def read_stream(resp):
    return [json.loads(line) for line in resp.text.splitlines() if line.strip()]


def test_meta_and_static(client):
    assert client.get("/").status_code == 200
    m = client.get("/api/meta?lang=kk").json()
    assert m["stats"]["sources"] >= 4 and m["stats"]["fragments"] > 0
    assert {c["id"] for c in m["collections"]} >= {"turkestan", "silk_road"}
    assert all(set(c["questions"]) == {"kk", "ru", "en"} for c in m["collections"])


def test_ask_streams_and_returns_evidence(client, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "generate", fake_generate(calls))
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)
    events = read_stream(client.post("/api/ask", json={"q": "По чьему приказу строили мавзолей Ясави?", "lang": "ru"}))
    kinds = [e["type"] for e in events]
    assert kinds[0] == "sources" and "delta" in kinds and kinds[-1] == "final"
    ans = events[-1]["answer"]
    assert ans["segments"][0]["cites"] == [1]
    ev = ans["evidence"][0]
    assert ev["n"] == 1 and ev["url"].startswith("https://") and ev["tier"] in (1, 2, 3) and ev["quotes"]
    assert ans["verify"]["facts"] >= 1
    # повторный такой же вопрос — из кэша, без вызова модели
    events2 = read_stream(client.post("/api/ask", json={"q": "По чьему приказу строили мавзолей Ясави?", "lang": "ru"}))
    assert events2[-1]["answer"]["cached"] and len(calls) == 1
    # и посреди разговора (есть история) — тоже сохранённый ответ: без платного вызова и без подмешивания прошлой темы
    hist = [{"role": "user", "content": "Что такое айтыс?"}, {"role": "assistant", "content": "Айтыс — состязание акынов."}]
    events3 = read_stream(client.post("/api/ask", json={"q": "По чьему приказу строили мавзолей Ясави?", "lang": "ru", "history": hist}))
    assert events3[-1]["answer"]["cached"] and len(calls) == 1
    # уточнение без сохранённого ответа идёт в модель вместе с историей
    read_stream(client.post("/api/ask", json={"q": "А почему именно он?", "lang": "ru", "history": hist}))
    assert len(calls) == 2 and calls[1]["history"] == hist


def test_factcheck_mode_uses_claim_search_and_no_history(client, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "generate", fake_generate(calls))
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)
    text = "Мавзолей Ясави построил Чингисхан. Арыстан Баб прожил 600 лет."
    read_stream(client.post("/api/ask", json={"q": text, "lang": "ru", "mode": "factcheck",
                                              "history": [{"role": "user", "content": "x"}]}))
    assert calls[0]["mode"] == "factcheck" and calls[0]["history"] == [] and calls[0]["n_hits"] >= 4


def test_generation_crash_with_base_exception_does_not_hang(client, monkeypatch):
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)

    def die(*a, **k):
        raise KeyboardInterrupt  # не наследует Exception — раньше поток ответа зависал навсегда
    monkeypatch.setattr(server, "generate", die)
    ans = read_stream(client.post("/api/ask", json={"q": "Что нашли на Куйрыктобе?", "lang": "ru"}))[-1]["answer"]
    assert ans["error"] == "unexpected"


def test_validation(client):
    assert client.post("/api/ask", json={"q": "", "lang": "ru"}).status_code == 422
    assert client.post("/api/ask", json={"q": "x" * 2000, "lang": "ru"}).status_code == 422


def test_offline_without_key(client, monkeypatch):
    monkeypatch.setattr(server.config, "has_api_key", lambda: False)
    ans = read_stream(client.post("/api/ask", json={"q": "Что такое айтыс?", "lang": "en"}))[-1]["answer"]
    assert ans["offline"] and ans["related"]


def test_model_error_is_reported_not_crashing(client, monkeypatch):
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)

    def boom(*a, **k):
        raise RuntimeError("internal details")
    monkeypatch.setattr(server, "generate", boom)
    r = client.post("/api/ask", json={"q": "Когда возник Отрар?", "lang": "ru"})
    ans = read_stream(r)[-1]["answer"]
    assert ans["error"] == "unexpected" and "internal details" not in r.text


def test_places_game_and_unknown_place(client):
    places = client.get("/api/places?lang=ru").json()
    assert len(places) >= 2 and all(-90 <= p["lat"] <= 90 and -180 <= p["lon"] <= 180 for p in places)
    game = client.get("/api/game?lang=kk").json()
    assert len(game) >= 8 and all(g["evidence"] and g["evidence"]["quotes"] for g in game)
    assert client.get("/api/place/no_such_source?lang=ru").status_code == 404


def test_quest_api(client):
    for lang in ("kk", "ru", "en"):
        q = client.get(f"/api/quest?lang={lang}").json()
        assert len(q["tasks"]) == 5 and q["title"]
        for t in q["tasks"]:
            assert 0 <= t["answer"] < len(t["options"]) and t["evidence"] and t["evidence"]["quotes"]
        assert {t["answer"] for t in q["tasks"]} != {0}  # правильный ответ не всегда первый


def test_learn_more_excludes_cited_sources(client, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "generate", fake_generate(calls))
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)
    ans = read_stream(client.post("/api/ask", json={"q": "Что нашли археологи на Куйрыктобе?", "lang": "ru"}))[-1]["answer"]
    cited = {e["source_id"] for e in ans["evidence"]}
    assert ans["more"] and len(ans["more"]) <= 3
    assert not cited & {m["source_id"] for m in ans["more"]}
    assert len({m["source_id"] for m in ans["more"]}) == len(ans["more"])  # без повторов


def test_health_reports_readiness(client):
    client.get("/api/meta")  # модель поиска уже загружена тестовым клиентом
    server.retriever()
    h = client.get("/api/health").json()
    assert h["ready"] is True and "model" in h and "llm" in h


def test_answer_language_follows_question_not_interface(client, monkeypatch):
    calls = []
    monkeypatch.setattr(server, "generate", fake_generate(calls))
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)
    q = "What was the significance of the Battle of Anyrakai?"
    ans = read_stream(client.post("/api/ask", json={"q": q, "lang": "ru"}))[-1]["answer"]
    # ответ может прийти из кэша тестов (такой же вопрос уже задавали) — тогда модель не вызывается
    assert ans["lang"] == "en" and all(c["lang"] == "en" for c in calls)
    # кнопка «Ответить на русском» под этим ответом: тот же английский вопрос, ответ — строго по-русски
    q2 = "Why do historians call Anyrakai a turning point for the Kazakh militia?"
    ans = read_stream(client.post("/api/ask", json={"q": q2, "lang": "kk", "force_lang": True}))[-1]["answer"]
    assert ans["lang"] == "kk" and all(c["lang"] == "kk" for c in calls if c["q"] == q2)


def test_parallel_sentence_from_same_article():
    r = server.retriever()
    ru = r.parallel("On both sides of the battle, which lasted several days, about 80,000 people fought.", "arch_99", "ru")
    assert ru and "80 000" in ru
    kk = r.parallel("Chinese sources say that the contemporaries of the Kangyu tribes - the Saks, Uysuns - were engaged "
                    "in cattle breeding, hunting and agriculture.", "arch_251", "kk")
    assert kk and "Қытай" in kk
    # фраза, которой в статье нет, — ничего не показываем
    assert r.parallel("The mausoleum was built by order of Timur in 1389.", "arch_99", "ru") is None


def test_localize_swaps_to_question_language_without_losing_numbers():
    from app.verify import numbers
    r = server.retriever()
    hits = r.search("Где произошла Аныракайская битва и какое значение она имела?", lang="ru", k=6)
    loc = r.localize(hits, "ru")
    assert sum(h.chunk.lang == "ru" for h in loc) >= sum(h.chunk.lang == "ru" for h in hits)
    assert {h.chunk.source_id for h in loc} <= {h.chunk.source_id for h in hits}
    before = set().union(*(numbers(h.chunk.text) for h in hits))
    after = set().union(*(numbers(h.chunk.text) for h in loc))
    assert before <= after


def test_disputes_match_question_and_api():
    assert server.matching_disputes("В каком году была Булантинская битва?") == ["bulanty"]
    assert "khanate_founding" in server.matching_disputes("Қазақ хандығы қашан құрылды?")
    assert "khanate_founding" not in server.matching_disputes("Кто такой Тауке-хан в Казахском ханстве?")
    assert "abulkhair" in server.matching_disputes("Who was Abulkhair?")
    assert server.matching_disputes("Кто построил мавзолей Ясави?") == []


def test_disputes_api_returns_evidence(client):
    items = client.get("/api/disputes?lang=kk").json()
    assert {d["id"] for d in items} >= {"bulanty", "anyrakai", "anyrakai_commander", "khanate_founding", "abulkhair"}
    for d in items:
        assert d["title"] and all(v["evidence"] and v["evidence"]["quotes"] for v in d["versions"]), d["id"]


def test_score_api_validates_against_real_game(client, tmp_path, monkeypatch):
    from app import leaderboard
    monkeypatch.setattr(leaderboard, "DB", tmp_path / "lb.sqlite")
    n = server.game_size("quest")
    ok = client.post("/api/score", json={"game": "quest", "name": "  Команда\u0007 3  ", "score": n, "total": n, "seconds": 42})
    assert ok.status_code == 200 and ok.json()["rank"] == 1 and ok.json()["top"][0]["name"] == "Команда 3"
    # подделка: вопросов больше, чем в игре, или очков больше вопросов
    assert client.post("/api/score", json={"game": "quest", "name": "x", "score": 100, "total": 100, "seconds": 1}).status_code == 422
    assert client.post("/api/score", json={"game": "quest", "name": "x", "score": n + 1, "total": n, "seconds": 1}).status_code == 422
    assert client.post("/api/score", json={"game": "chess", "name": "x", "score": 1, "total": n, "seconds": 1}).status_code == 422
    assert client.get("/api/leaderboard?game=quest").json()[0]["score"] == n


def test_routes_use_source_coordinates_and_disputes(client):
    routes = client.get("/api/routes?lang=kk").json()
    r = next(x for x in routes if x["id"] == "dzungar_1726_1730")
    assert [s["source_id"] for s in r["stops"]] == ["arch_454", "arch_118", "arch_48"]
    assert all(-90 < s["lat"] < 90 and s["url"].startswith("https://") for s in r["stops"])
    assert r["stops"][1]["disputes"] and r["stops"][2]["disputes"]  # Буланты и Аныракай — спорные даты/командование


def test_wikipedia_language_versions_are_not_swapped():
    r = server.retriever()
    ru = next(c for c in r.chunks if c.source_id == "wiki_kazakh_khanate" and c.lang == "ru" and "Керей" in c.text)
    from app.retriever import Hit
    assert r.localize([Hit(ru, 1.0)], "en")[0].chunk.id == ru.id   # разные статьи — без подмены
    assert r.parallel("Основателями ханства были соправители Керей и Джанибек", "wiki_kazakh_khanate", "en") is None


def test_new_round_prefers_unseen_questions(client):
    first = client.get("/api/quest?lang=ru").json()["tasks"]
    assert len(first) == server.QUEST_N
    seen = ",".join(t["id"] for t in first)
    second = client.get(f"/api/quest?lang=ru&exclude={seen}").json()["tasks"]
    pool = len(server._yaml("quest.yaml")["tasks"])
    fresh = [t for t in second if t["id"] not in seen.split(",")]
    assert len(fresh) == min(server.QUEST_N, pool - server.QUEST_N)          # сначала невиденные
    same = client.get(f"/api/quest?lang=kk&ids={seen}").json()["tasks"]        # смена языка — тот же набор
    assert [t["id"] for t in same] == [t["id"] for t in first]
    game = client.get("/api/game?lang=en").json()
    assert len(game) == server.GAME_N and len({g["id"] for g in game}) == server.GAME_N


def test_pick_fills_with_oldest_seen_not_last_round():
    pool = [{"id": f"q{i}"} for i in range(1, 8)]
    # всё видено: q1..q5 давно, q6,q7 — в прошлом раунде
    got = server.pick(pool, 5, "q1,q2,q3,q4,q5,q6,q7", "")
    assert {it["id"] for it in got} == {"q1", "q2", "q3", "q4", "q5"}
    got = server.pick(pool, 3, "q1,q2,q3,q4", "")
    assert {it["id"] for it in got} == {"q5", "q6", "q7"}   # сначала невиденные


def test_disputes_rotation_shows_unseen_first(client):
    first = client.get("/api/disputes?lang=ru&n=5").json()
    assert len(first) == 5
    seen = ",".join(d["id"] for d in first)
    second = client.get(f"/api/disputes?lang=ru&n=5&exclude={seen}").json()
    total = len(server.disputes())
    fresh = [d for d in second if d["id"] not in seen.split(",")]
    assert len(fresh) == min(5, total - 5)
    assert server.matching_disputes("Когда умер Тауке-хан?") == ["tauke_death"]
    assert "kasym_reign" in server.matching_disputes("Сколько лет правил Касым хан?")


def test_source_library_lists_every_source(client):
    lib = client.get("/api/sources?lang=kk").json()
    assert len(lib) == len(server.sources())
    assert all(s["fragments"] > 0 and s["langs"] and s["url"].startswith("https://") for s in lib)
    assert {s["tier"] for s in lib} == {1, 2, 3}
    assert lib == sorted(lib, key=lambda s: (s["tier"], s["title"]))
    assert any(s["has_place"] for s in lib)


def test_map_tours_have_all_stops_with_coordinates(client):
    routes = {r["id"]: r for r in client.get("/api/routes?lang=ru").json()}
    assert all(r["line"] is not False for r in routes.values())  # на карте только маршруты-последовательности
    assert len(routes["silk_cities"]["stops"]) == 6 and routes["silk_cities"]["line"] is True


def test_limit_returns_fragments_not_error_page(client, monkeypatch):
    from app import limits
    limits.reset()
    monkeypatch.setattr(server.config, "has_api_key", lambda: True)
    monkeypatch.setattr(limits, "DAILY_LIMIT", 1)
    monkeypatch.setattr(server, "generate", fake_generate([]))
    q1, q2 = "Что нашли на Куйрыктобе? (лимит 1)", "Что нашли на Куйрыктобе? (лимит 2)"
    read_stream(client.post("/api/ask", json={"q": q1, "lang": "ru"}))
    ans = read_stream(client.post("/api/ask", json={"q": q2, "lang": "ru"}))[-1]["answer"]
    assert ans["error"] == "limit_daily" and ans["related"]
    limits.reset()


def test_dispute_evidence_added_for_disputed_topic():
    lang, hits, _ = server.prepare("Казахское ханство основано в 1465 году?", "ru", "factcheck")
    texts = " ".join(h.chunk.text for h in hits)
    assert "1465" in texts and ("1470" in texts) and ("1458" in texts)   # все версии спора видны модели
    lang, hits, _ = server.prepare("Кто построил мавзолей Ясави?", "ru", "answer")
    assert all(h.score > 0 for h in hits)   # вне спорных тем — ничего не добавляется



def test_registry_hints():
    # вопрос о теме тезиса: проверенные цитаты об основателях попадают в выдачу даже при непривычной формулировке
    _, hits, _ = server.prepare("Which khans started the Kazakh Khanate?", "en", "answer")
    assert any(w in h.chunk.text for h in hits for w in ("Kerei", "Керей"))


def test_term_tooltips_explain_meaning(client):
    terms = client.get("/api/terms").json()
    assert len(terms) >= 15
    for tm in terms:
        d = client.get(f"/api/term/{tm['id']}?lang=kk").json()
        assert set(d["names"]) == {"kk", "ru", "en"}
        for lg in ("kk", "ru", "en"):  # пояснение на каждом языке, на своём алфавите
            text = client.get(f"/api/term/{tm['id']}?lang={lg}").json()["def"]
            assert 15 <= len(text) <= 220, (tm["id"], lg)
            assert bool(re.search(r"[A-Za-z]{3}", re.sub(r"\b[IVXLC]+\b", "", text))) == (lg == "en"), (tm["id"], lg, text)
    # названия мест и омонимы не считаются терминами
    tamga = next(t for t in server.terms() if t["id"] == "tamga")
    assert server.term_regex(tamga).search("урочище Тамгалы") is None
    zhuz = next(t for t in server.terms() if t["id"] == "zhuz")
    assert server.term_regex(zhuz).search("бес жүз жыл") is None
    assert client.get("/api/term/nope").status_code == 404


def test_every_route_stop_has_a_located_source(client):
    # точка без источника с координатами молча пропадает с карты — тест не даёт этого допустить
    import yaml
    data = yaml.safe_load((server.config.DATA_DIR / "routes.yaml").read_text(encoding="utf-8"))["routes"]
    api = {r["id"]: r for r in client.get("/api/routes?lang=kk").json()}
    assert len(api) >= 2
    for r in data:
        assert len(api[r["id"]]["stops"]) == len(r["stops"]), r["id"]
        for st in r["stops"]:
            assert set(st["date"]) == set(st["what"]) == {"kk", "ru", "en"}, (r["id"], st["source"])


def test_routes_have_known_order():
    # путь (way) или хронология (time) — от этого зависит вид линии и пояснение в легенде
    import yaml
    for r in yaml.safe_load((server.config.DATA_DIR / "routes.yaml").read_text(encoding="utf-8"))["routes"]:
        assert r.get("order", "way") in {"way", "time"}, r["id"]


def test_quote_translation_for_english_only_source():
    q = "Aitysh/Aitys is a contest centred on improvised oral poetry spoken or sung to the accompaniment of traditional musical instruments"
    ru = server.translate_quote("ich_aitys", q, "ru")
    kk = server.translate_quote("ich_aitys", q, "kk")
    assert ru and ru.startswith("Айтыс — это состязание") and kk and "суырыпсалма" in kk
    assert server.translate_quote("ich_aitys", q, "en") is None and server.translate_quote("arch_45", q, "ru") is None


def test_full_fragment_translation_never_mixes_languages():
    from app.corpus import read_chunks
    chunks = [c for c in read_chunks() if c.source_id in ("ich_assyk", "sci_bilyalova_2018", "unesco_yasawi")]
    assert {c.source_id for c in chunks} == {"ich_assyk", "sci_bilyalova_2018", "unesco_yasawi"}
    for c in chunks:
        for lang in {"kk", "ru", "en"} - {c.lang}:
            full = server.translate_text(c.source_id, c.text, lang, c.lang)
            assert full, (c.source_id, c.lang, lang)
            if lang == "en":
                assert not __import__("re").search(r"[А-Яа-яЁё]{4,}", full), (c.source_id, full[:80])
    # фрагмент с незнакомым предложением — целиком без перевода, а не наполовину
    c = chunks[0]
    assert server.translate_text(c.source_id, c.text + " Completely unknown sentence here.", "ru", c.lang) is None


def test_quote_translation_from_russian_original():
    q = "Казахское ханство"
    from app.corpus import read_chunks
    c = next(c for c in read_chunks() if c.source_id == "sci_bilyalova_2018")
    first = __import__("re").split(r"(?<=[.!?…])\s+", c.text)[0]
    kk = server.translate_quote(c.source_id, first, "kk", "ru")
    en = server.translate_quote(c.source_id, first, "en", "ru")
    assert kk and __import__("re").search(r"[әғқңөұүһі]", kk, __import__("re").I) and en and q not in en


def test_quote_translation_uses_position_in_fragment():
    # короткие обрывки («1723 ж.») не должны подмешиваться к чужим цитатам: предложения берутся по месту цитаты
    from app.corpus import read_chunks
    c = next(c for c in read_chunks() if c.source_id == "arch_454" and c.lang == "kk" and "Ордабасы – халықтың" in c.text)
    q = "Ордабасы – халықтың береке-бірлігінің, тәуелсіздігі мен бостандығының нышаны."
    ru = server.translate_quote(c.source_id, q, "ru", "kk", c.text)
    assert ru == "Ордабасы — символ согласия и единства народа, его независимости и свободы."


def test_source_meta_in_site_language():
    lic = "UNESCO, Representative List of the Intangible Cultural Heritage of Humanity (inscribed 2016)"
    assert server.meta_text(lic, "ru").endswith("(включено в 2016 г.)")
    assert "2016 жылы" in server.meta_text(lic, "kk") and server.meta_text(lic, "en") == lic
    assert server.meta_text("К. М. Байпаков / K. M. Baipakov, Archaeology.kz", "en", author=True) == "K. M. Baipakov, Archaeology.kz"
    assert server.meta_text("К. М. Байпаков / K. M. Baipakov, Archaeology.kz", "kk", author=True) == "К. М. Байпаков, Archaeology.kz"
    # «/» внутри библиографической записи лицензии не трогаем
    assert " / Под ред." in server.meta_text("Книга / Под ред. X", "en")
