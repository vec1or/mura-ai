from app.lang import detect_lang


def test_question_language_wins_over_interface():
    assert detect_lang("What was the significance of the Battle of Anyrakai?", "ru") == "en"
    assert detect_lang("Бұланты шайқасы қай жылы болды?", "ru") == "kk"
    assert detect_lang("Когда была Аныракайская битва?", "en") == "ru"


def test_ambiguous_keeps_interface_language():
    assert detect_lang("1730?", "kk") == "kk"
    assert detect_lang("Отрар", "kk") == "kk"          # кириллица без казахских букв в kk-интерфейсе
    assert detect_lang("UNESCO Яссави", "en") == "en"   # смешанный текст
