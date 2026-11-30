"""Проверка ответа по цитатам: числа и даты должны подтверждаться источником."""
from types import SimpleNamespace as NS

from app.verify import check_answer, check_segment, numbers


def test_numbers_normalization():
    assert numbers("высота 38,7 м, построен в 1389–1405 гг.") == {"38.7", "1389", "1405"}
    assert numbers("height 38.7 meters") == {"38.7"}
    # римские века: латиница и кириллица (казахские тексты пишут «ХІV»)
    assert "14" in numbers("перестроен в XIV веке")
    assert "14" in numbers("ХІV ғасырда қайта жөнделген")
    assert "12" in numbers("крипта (XII в.)")
    # одиночные цифры и местоимение I не считаются фактами
    assert numbers("I think 3 rooms") == set()


def test_text_without_facts_is_ok_even_without_citation():
    c = check_segment("Это народное предание, а не исторический факт.", [], [])
    assert c.ok and not c.has_facts


def test_fact_without_citation_is_flagged():
    c = check_segment("Мавзолей построен в 1395 году.", [], [])
    assert not c.ok and not c.cited


def test_translated_citation_with_same_numbers_is_ok():
    c = check_segment("Строительство остановилось в 1405 году со смертью Тимура.",
                      ["Construction of the building was halted in 1405, with the death of Timur"], [])
    assert c.ok


def test_wrong_number_is_flagged():
    # модель «ошиблась» датой — в цитате 1405, в ответе 1404
    c = check_segment("Работы остановились в 1404 году.", ["halted in 1405"], ["Construction was halted in 1405."])
    assert not c.ok and c.unmatched == {"1404"}


def test_number_from_surrounding_source_text_is_accepted():
    # цитата короткая, но число есть в том же фрагменте источника
    c = check_segment("Высота мавзолея 38,7 м.", ["Rectangular in plan"],
                      ["Rectangular in plan and 38.7 meters in height, the mausoleum is one of the largest"])
    assert c.ok


def test_roman_vs_arabic_century():
    c = check_segment("Мазар перестроен в 14 веке.", ["Мазар перестроен в XIV веке."], [])
    assert c.ok


def _seg(text, quotes):
    return NS(text=text, citations=[NS(cited_text=q, hit_index=0) for q in quotes])


def test_summary_sentence_supported_by_other_quotes_of_answer():
    hits = [NS(chunk=NS(text="Одно из крупных сражений произошло в 1727 г. на берегу реки Буланты. Войско 30 000 чел."))]
    segs = [_seg("По данным большинства источников, битва произошла в 1727 году.", []),
            _seg("Сражение произошло в 1727 г. на берегу реки Буланты", ["Одно из крупных сражений произошло в 1727 г. на берегу реки Буланты."])]
    first, second = check_answer(segs, hits)
    assert first.ok and first.summary and not first.cited
    assert second.ok


def test_summary_sentence_number_only_in_chunk_is_not_enough():
    # число есть в тексте фрагмента, но не в дословных цитатах ответа — подтверждением не считается
    hits = [NS(chunk=NS(text="Войско численностью 30 000 чел. Битва в 1727 г."))]
    segs = [_seg("Войско насчитывало 30 000 человек.", []), _seg("Битва была в 1727 г.", ["Битва в 1727 г."])]
    first, _ = check_answer(segs, hits)
    assert not first.ok and first.unmatched == {"30000"}


def test_uncited_numbers_without_any_quotes_stay_flagged():
    first, = check_answer([_seg("Мавзолей построен в 1395 году.", [])], [])
    assert not first.ok


def test_thousands_separators_match_across_languages():
    assert numbers("около 80 000 человек") == numbers("about 80,000 people") == {"80000"}
    assert numbers("30 000 чел.") == {"30000"}
    assert numbers("высота 38,7 м") == {"38.7"}
    assert numbers("в 1727, 1728 гг.") == {"1727", "1728"}
    c = check_segment("С обеих сторон билось около 80 000 человек.", ["about 80,000 people fought"], [])
    assert c.ok
