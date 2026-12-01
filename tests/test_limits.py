from app import limits


def test_per_ip_and_daily_limits(monkeypatch):
    limits.reset()
    monkeypatch.setattr(limits, "PER_IP_PER_MIN", 2)
    monkeypatch.setattr(limits, "DAILY_LIMIT", 3)
    t0 = 1_000_000.0
    assert limits.allow("a", t0) is None
    assert limits.allow("a", t0 + 1) is None
    assert limits.allow("a", t0 + 2) == "rate"          # третий вопрос за минуту с одного адреса
    assert limits.allow("b", t0 + 3) is None            # другой посетитель — можно
    assert limits.allow("c", t0 + 4) == "daily"         # на сайт за сутки — не больше 3
    limits.reset()


def test_rate_window_slides(monkeypatch):
    limits.reset()
    monkeypatch.setattr(limits, "PER_IP_PER_MIN", 1)
    monkeypatch.setattr(limits, "DAILY_LIMIT", 0)
    assert limits.allow("a", 0.0) is None
    assert limits.allow("a", 30.0) == "rate"
    assert limits.allow("a", 61.0) is None              # прошла минута
    limits.reset()
