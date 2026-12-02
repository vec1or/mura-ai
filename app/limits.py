"""Защита баланса API: лимит платных запросов к Claude на посетителя и на весь сайт за сутки.

Сохранённые (кэшированные) ответы лимит не расходуют. Когда лимит исчерпан, Mura не ломается:
показывает найденные фрагменты источников с пометкой «лимит» (как в офлайн-режиме).
Настройки — переменные окружения:
  MURA_PER_IP_PER_MIN  — новых вопросов к Claude с одного адреса в минуту (по умолчанию 6)
  MURA_DAILY_LLM_LIMIT — платных запросов на весь сайт за сутки (по умолчанию 300; 0 — без лимита)
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

PER_IP_PER_MIN = int(os.environ.get("MURA_PER_IP_PER_MIN", "6"))
DAILY_LIMIT = int(os.environ.get("MURA_DAILY_LLM_LIMIT", "300"))

_lock = threading.Lock()
_recent: dict[str, deque] = defaultdict(deque)
_day = {"date": "", "count": 0}


def allow(ip: str, now: float | None = None) -> str | None:
    """None — запрос к Claude разрешён (и учтён); иначе причина отказа: 'rate' или 'daily'."""
    now = time.time() if now is None else now
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    with _lock:
        if _day["date"] != today:
            _day.update(date=today, count=0)
        if DAILY_LIMIT and _day["count"] >= DAILY_LIMIT:
            return "daily"
        if len(_recent) > 1000:  # редкая уборка старых посетителей
            for k in [k for k, v in _recent.items() if not v or now - v[-1] > 60]:
                del _recent[k]
        q = _recent[ip or "?"]
        while q and now - q[0] > 60:
            q.popleft()
        if PER_IP_PER_MIN and len(q) >= PER_IP_PER_MIN:
            return "rate"
        q.append(now)
        _day["count"] += 1
        return None


def reset() -> None:
    with _lock:
        _recent.clear()
        _day.update(date="", count=0)
