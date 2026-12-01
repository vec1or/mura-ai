"""Таблица лидеров для «Миф или факт?» и квеста: соревнование зала на финале.

Хранится локально в SQLite (data/cache, не в git). Больше верных ответов — выше; при равенстве — быстрее.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from app.config import CACHE_PATH

DB = CACHE_PATH.parent / "leaderboard.sqlite"
_lock = threading.Lock()


def _con(path: Path | None) -> sqlite3.Connection:
    path = path or DB
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS scores (id INTEGER PRIMARY KEY, game TEXT, name TEXT, score INTEGER,"
                " total INTEGER, seconds INTEGER, ts REAL)")
    return con


def add(game: str, name: str, score: int, total: int, seconds: int, path: Path | None = None) -> int:
    """Сохраняет результат и возвращает его место в таблице."""
    with _lock:
        con = _con(path)
        try:
            cur = con.execute("INSERT INTO scores (game, name, score, total, seconds, ts) VALUES (?,?,?,?,?,?)",
                              (game, name, score, total, seconds, time.time()))
            rid = cur.lastrowid
            con.commit()
            return 1 + con.execute(
                "SELECT COUNT(*) FROM scores WHERE game=? AND (score>? OR (score=? AND seconds<?)"
                " OR (score=? AND seconds=? AND id<?))", (game, score, score, seconds, score, seconds, rid)).fetchone()[0]
        finally:
            con.close()


def top(game: str, n: int = 10, path: Path | None = None) -> list[dict]:
    with _lock:
        con = _con(path)
        try:
            rows = con.execute("SELECT name, score, total, seconds FROM scores WHERE game=?"
                               " ORDER BY score DESC, seconds ASC, id ASC LIMIT ?", (game, n)).fetchall()
            count = con.execute("SELECT COUNT(*) FROM scores WHERE game=?", (game,)).fetchone()[0]
        finally:
            con.close()
    return [{"rank": i, "name": r[0], "score": r[1], "total": r[2], "seconds": r[3], "players": count}
            for i, r in enumerate(rows, 1)]
