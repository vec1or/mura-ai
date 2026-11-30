from app.geo import overlaps, parse_period


def test_parse_periods():
    assert parse_period("1101 – 2000") == (1101, 2000)
    assert parse_period("799 до н.э. – 400 н.э.") == (-799, 400)
    assert parse_period("-100 – 1800") == (-100, 1800)
    assert parse_period("1389 – 1405") == (1389, 1405)
    assert parse_period("100 BCE – 1800") == (-100, 1800)
    assert parse_period("XII – начало ХХ в.") == (1101, 1901)
    assert parse_period("") is None and parse_period(None) is None
    assert parse_period("неизвестно") is None


def test_overlaps():
    assert overlaps((1389, 1405), 1400, 1500)
    assert not overlaps((1389, 1405), 1500, 1600)
    assert overlaps(None, 0, 10)  # без периода памятник показывается всегда
