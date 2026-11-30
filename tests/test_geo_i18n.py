from app.geo_i18n import mtype, region, title, translit


def test_region_and_type():
    assert region("Карагандинская область", "kk") == "Қарағанды облысы"
    assert region("Карагандинская область", "en") == "Karaganda Region"
    assert region("Түркістан облысы", "ru") == "Туркестанская область"
    assert mtype("Комплекс, Мавзолей", "kk") == "Кешен, Кесене"
    assert mtype("Мавзолей", "ru") == "Мавзолей"


def test_titles_keep_proper_names():
    assert title("Могильник Байкара 3", "kk") == "Байкара 3 қорымы"
    assert title("Могильник Байкара 3", "en") == "Baykara 3 burial ground"
    assert title("Сыгнак, городище", "kk") == "Сыгнак қалашығы"
    assert title("Ордабасы – символ единения народа", "en") == "Ordabasy"
    assert title("Ордабасы – символ единения народа", "kk") == "Ордабасы – символ единения народа"  # не угадываем


def test_translit_kazakh_letters():
    assert translit("Қорқыт") == "Qorqyt"
