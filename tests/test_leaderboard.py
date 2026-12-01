from app import leaderboard


def test_ranking_more_correct_then_faster(tmp_path, monkeypatch):
    monkeypatch.setattr(leaderboard, "DB", tmp_path / "lb.sqlite")
    assert leaderboard.add("myth", "Айгерім", 8, 11, 90) == 1
    assert leaderboard.add("myth", "Ерлан", 10, 11, 120) == 1      # больше верных — выше
    assert leaderboard.add("myth", "Dana", 10, 11, 60) == 1        # столько же, но быстрее
    assert leaderboard.add("quest", "Other", 5, 5, 10) == 1        # другая игра — своя таблица
    names = [r["name"] for r in leaderboard.top("myth")]
    assert names == ["Dana", "Ерлан", "Айгерім"]
    assert leaderboard.top("myth")[0]["players"] == 3
