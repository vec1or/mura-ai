from app.lang import detect_lang


def test_question_language_wins_over_interface():
    assert detect_lang("What was the significance of the Battle of Anyrakai?", "ru") == "en"
    assert detect_lang("Бұланты шайқасы қай жылы болды?", "ru") == "kk"
    assert detect_lang("Когда была Аныракайская битва?", "en") == "ru"


def test_ambiguous_keeps_interface_language():
    assert detect_lang("1730?", "kk") == "kk"
    assert detect_lang("Отрар", "kk") == "kk"          # кириллица без казахских букв в kk-интерфейсе
    assert detect_lang("UNESCO Яссави", "en") == "en"   # смешанный текст


def test_russian_text_with_kazakh_names_stays_russian():
    # казахские названия в русском тексте не переключают ответ на казахский
    ru = ("Позже в этом комплексе хранились подлинные свитки с законами «Жеті Жарғы», принятыми Касым-ханом "
          "в 1465 году. А неподалёку, в урочище Тамгалы, мастера высекли петроглифы.")
    assert detect_lang(ru, "kk") == "ru"
    assert detect_lang("Что такое «Жеті жарғы»?", "kk") == "ru"
    assert detect_lang("Кто такой Әбілқайыр?", "kk") == "ru"
    assert detect_lang("Қазақ хандығын 1465 жылы Әбілқайыр хан құрды.", "ru") == "kk"
    assert detect_lang("Абай кім?", "ru") == "kk"
    assert detect_lang("Тараз туралы айт", "kk") == "kk"
