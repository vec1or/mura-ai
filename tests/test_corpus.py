"""Корпус: разбиение на фрагменты, удаление списка литературы, разметка преданий."""
from app.corpus import Source, build_chunks, chunk_text, classify, load_sources


def make_src(markers=("аңыз", "предани", "legend")):
    return Source(id="t", ref=0, topics=["otrar"], author="a", title={"ru": "t"}, url={"ru": "u"},
                  license="", default_type="fact", legend_markers=list(markers))


def test_classify_word_start_only():
    src = make_src()
    # «маңызды» содержит подстроку «аңыз», но это не предание
    assert classify("Мешіттің тарихи маңыздылығы ешқандай күмән келтірмейді.", src) == "fact"
    assert classify("Ел арасында мынадай аңыз бар.", src) == "legend"
    assert classify("По народному преданию, бык рушил стены.", src) == "legend"


def test_bibliography_and_duplicates_removed():
    text = "Первый абзац о мавзолее.\nПервый абзац о мавзолее.\nИсточники\nИванов И. Книга. – М., 1990."
    chunks = chunk_text(text, make_src())
    joined = " ".join(c[1] for c in chunks)
    assert joined.count("Первый абзац") == 1
    assert "Иванов" not in joined


def test_legend_not_merged_with_facts():
    text = ("Мавзолей построен из жжёного кирпича, высота 12 м.\n"
            "По народному преданию, бык разрушал стены мазара.\n"
            "В 1909 году мечеть перестроили.")
    chunks = chunk_text(text, make_src())
    types = [c[2] for c in chunks]
    assert types == ["fact", "legend", "fact"]


def test_short_intro_joins_legend():
    text = "Осыған орай ел арасында таралған мынадай аңыз бар:\n«Көк өгіз келіп, дуалдарды құлатып кетеді...»"
    chunks = chunk_text(text, make_src())
    assert len(chunks) == 1 and chunks[0][2] == "legend"


def test_real_corpus_sanity():
    chunks = build_chunks()
    sources = load_sources()
    assert len(sources) >= 4  # база расширяется; базовые 4 источника обязаны быть
    assert {"unesco_yasawi", "otrar_oasis", "arystanbab_archaeology", "arystanbab_museum"} <= set(sources)
    assert {c.lang for c in chunks} == {"kk", "ru", "en"}
    # у каждого источника есть фрагменты; предания есть, но их меньшинство
    assert {c.source_id for c in chunks} == set(sources)
    n_leg = sum(c.type == "legend" for c in chunks)
    assert 0 < n_leg < len(chunks) / 4
    # легенда о быке размечена как предание на всех трёх языках
    bull = [c for c in chunks if c.source_id == "arystanbab_museum"
            and any(k in c.text.lower() for k in ("көк өгіз", "голубом быке", "blue bull"))]
    assert {c.lang for c in bull} == {"kk", "ru", "en"}
    assert all(c.type == "legend" for c in bull)
    # в фрагменты не попал список литературы
    assert not any(c.text.startswith(("Источники", "Деректер")) for c in chunks)


def test_glossary_expansion():
    from app.retriever import expand_query

    exp = expand_query("Ясауи кесенесінің күмбезі қандай?")
    assert "mausoleum" in exp and "dome" in exp and "купол" in exp
    # вопросы вне тем не расширяются
    assert expand_query("Кто был первым президентом Казахстана?") == ""
    # формы на языке вопроса не дублируются
    assert "кесене" not in expand_query("Ясауи кесенесі")


def test_legendary_epithet_is_not_a_legend_marker():
    src = make_src(("легенд", "legend"))
    assert classify("Мавзолей легендарного батыра построен в XIX веке.", src) == "fact"
    assert classify("A legendary hero is buried here.", src) == "fact"
    assert classify("По легенде, батыр похоронен здесь.", src) == "legend"


def test_bibliography_on_same_line_is_cut():
    chunks = chunk_text("Описание памятника.\nИсточники Байпаков К.М. Урбанизация. – Алматы, 2012.", make_src())
    assert "Байпаков" not in " ".join(c[1] for c in chunks)


def test_split_claims_adds_subject_only_when_missing():
    from app.retriever import split_claims

    parts = split_claims("Мавзолей Ходжи Ахмеда Ясави построил Чингисхан в XIII веке, и его строительство было "
                         "полностью завершено. В 2003 году мавзолей внесли в список ЮНЕСКО. Арыстан Баб прожил 600 лет.")
    assert parts[0].startswith("Мавзолей Ходжи Ахмеда Ясави построил Чингисхан")
    assert len(parts) == 4
    assert "yassawi" in parts[1] and "yassawi" in parts[2]  # подлежащее восстановлено (формы kk + en)
    assert parts[3] == "Арыстан Баб прожил 600 лет."  # своё имя собственное — без чужого контекста


def test_split_claims_keeps_last_sentences_of_long_text():
    from app.retriever import split_claims
    text = ("В конце XIV века по приказу Амира Тимура в городе Ясы началось возведение мавзолея Ходжи Ахмеда Ясави. "
            "Согласно народной легенде, огромный бык разрушал строящиеся стены, пока Тимуру во сне не явился старец. "
            "Позже в этом комплексе хранились подлинные свитки с законами, принятыми Касым-ханом в 1465 году. "
            "А неподалёку, в урочище Тамгалы, древние мастера высекли на скалах свыше пяти тысяч петроглифов.")
    parts = split_claims(text)
    # дробление по запятым не вытесняет последнее предложение из проверки
    assert any("Тамгалы" in p for p in parts)
