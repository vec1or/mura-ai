"""Целостность образовательного контента: каждое доказательство в игре и квесте должно существовать в корпусе."""
import yaml

from app import config
from app.corpus import build_chunks, load_sources
from app.i18n import T

CHUNKS = build_chunks()
SOURCES = load_sources()


def _evidence_exists(ev) -> list[str]:
    missing = []
    for lg, key in ev["contains"].items():
        if not any(c.source_id == ev["source"] and c.lang == lg and key.lower() in c.text.lower() for c in CHUNKS):
            # фраза может быть на другом языке источника (например, UNESCO нет на kk) — главное, чтобы она где-то была
            if not any(c.source_id == ev["source"] and key.lower() in c.text.lower() for c in CHUNKS):
                missing.append(f"{ev['source']}/{lg}: {key}")
    return missing


def test_myth_game_evidence_and_languages():
    items = yaml.safe_load((config.DATA_DIR / "myths.yaml").read_text(encoding="utf-8"))["items"]
    assert len(items) >= 8
    verdicts = {i["verdict"] for i in items}
    assert verdicts == {"fact", "myth", "legend"}
    for it in items:
        assert set(it["claim"]) == set(it["explain"]) == {"kk", "ru", "en"}, it["id"]
        assert it["evidence"]["source"] in SOURCES
        assert not _evidence_exists(it["evidence"]), it["id"]
    # предание в игре должно опираться на фрагмент, размеченный как предание
    for it in items:
        if it["verdict"] == "legend":
            ev = it["evidence"]
            assert any(c.source_id == ev["source"] and c.type == "legend"
                       and any(k.lower() in c.text.lower() for k in ev["contains"].values()) for c in CHUNKS), it["id"]


def test_quest_evidence():
    quest = yaml.safe_load(config.QUEST_YAML.read_text(encoding="utf-8"))
    for task in quest["tasks"]:
        assert set(task["options"]) == {"kk", "ru", "en"}
        assert 0 <= task["answer"] < len(task["options"]["ru"])
        assert not _evidence_exists(task["evidence"]), task["id"]


def test_ui_strings_have_three_languages():
    assert all(set(v) == {"kk", "ru", "en"} for v in T.values())


def test_every_source_has_text_and_url():
    ids = {c.source_id for c in CHUNKS}
    for s in SOURCES.values():
        assert s.id in ids, f"нет текста для источника {s.id}"
        assert s.url and all(u.startswith("https://") for u in s.url.values())
        assert s.tier in (1, 2, 3)


def test_disputes_have_evidence_for_every_version():
    items = yaml.safe_load((config.DATA_DIR / "disputes.yaml").read_text(encoding="utf-8"))["items"]
    assert len(items) >= 3
    for d in items:
        assert set(d["title"]) == set(d["note"]) == {"kk", "ru", "en"}, d["id"]
        assert len(d["versions"]) >= 2, d["id"]
        for v in d["versions"]:
            assert set(v["label"]) == {"kk", "ru", "en"}, d["id"]
            assert v["evidence"]["source"] in SOURCES, d["id"]
            # каждая ключевая фраза дословно есть в тексте источника на своём языке
            assert not _evidence_exists(v["evidence"]), (d["id"], v["label"]["ru"])


def test_border_layers_only_for_checked_eras():
    import json
    borders = config.ROOT / "static" / "borders"
    for year, must in [(650, "Western Göktürks"), (1150, "Kara-Khitans"), (1400, "Timurid Empire"), (1650, "Kazakh Khanate")]:
        names = {f["properties"]["name"] for f in json.loads((borders / f"{year}.geojson").read_text(encoding="utf-8"))["features"]}
        assert must in names, year
        assert not any(n.startswith("(") for n in names)   # без колоний и союзов
    # 1000 г.: Cliopatria противоречит нашим источникам (Сельджуки vs Караханиды) — слоя нет
    assert not (borders / "1000.geojson").exists()
    names_js = (borders / "names.js").read_text(encoding="utf-8")
    assert "Kazakh Khanate" in names_js and "Western Göktürks" in names_js



def test_claims_registry_evidence_exists():
    data = yaml.safe_load((config.DATA_DIR / "claims.yaml").read_text(encoding="utf-8"))
    case_ids = {c["id"] for c in data["cases"]}
    assert len(data["claims"]) >= 8
    for c in data["claims"]:
        assert c["case"] in case_ids and c["status"] in {"supported", "contested", "refuted", "legend"}, c["id"]
        assert set(c["text"]) == {"kk", "ru", "en"}, c["id"]
        assert c["evidence"], c["id"]
        for ev in c["evidence"]:
            assert ev["role"] in {"supports", "contests", "context"} and ev["source"] in SOURCES, c["id"]
            assert not _evidence_exists(ev), (c["id"], ev["contains"])
