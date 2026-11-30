"""Проверка ответа по цитатам: числа и даты должны подтверждаться источником."""
from app.verify import check_segment, numbers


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
