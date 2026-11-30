"""Подготовка корпуса: чтение источников, разбиение на смысловые фрагменты, разметка типа сведений, SQLite."""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

import yaml

from app.config import DB_PATH, LANGS, SOURCES_DIR, SOURCES_YAML

# Заголовки списка литературы: всё после них в фрагменты не попадает.
BIBLIO_HEADERS = {"источники", "деректер", "әдебиеттер", "sources", "references", "literature", "пайдаланылған әдебиеттер"}

TARGET_CHARS = 900
MAX_CHARS = 1500


@dataclass
class Source:
    id: str
    ref: int
    topics: list[str]
    author: str
    title: dict[str, str]
    url: dict[str, str]
    license: str
    default_type: str
    legend_markers: list[str] = field(default_factory=list)
    # Метаданные: регион, период, тип памятника, координаты, изображение; tier — уровень надёжности источника
    # (1 — международная организация/ЮНЕСКО, 2 — научное или музейное учреждение РК, 3 — энциклопедия)
    meta: dict = field(default_factory=dict)
    tier: int = 2
    collection: str = "monuments"

    def title_for(self, lang: str) -> str:
        return self.title.get(lang) or self.title.get("en") or next(iter(self.title.values()))

    def url_for(self, lang: str) -> str:
        return self.url.get(lang) or self.url.get("en") or next(iter(self.url.values()))


@dataclass
class Chunk:
    id: int
    source_id: str
    lang: str
    section: str
    text: str
    type: str  # fact | legend
    topics: list[str]


def load_sources() -> dict[str, Source]:
    """Все реестры источников: data/sources.yaml (ручной) + data/sources_*.yaml (собранные скриптами)."""
    out: dict[str, Source] = {}
    for path in [SOURCES_YAML, *sorted(SOURCES_YAML.parent.glob("sources_*.yaml"))]:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for s in raw.get("sources", []):
            # источник без локального текста (например, тексты каталога не скачаны) пропускаем
            if s["id"] not in out and any((SOURCES_DIR / f"{s['id']}.{lg}.txt").exists() for lg in LANGS):
                out[s["id"]] = Source(**s)
    return out


def _paragraphs(text: str) -> list[tuple[str, str]]:
    """Возвращает [(section, paragraph)], без дублей и без списка литературы."""
    out, seen, section = [], set(), ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        low = line.lower()
        # «Источники» отдельной строкой или в одной строке с первой записью («Источники Байпаков К.М. …»)
        if low.rstrip(":") in BIBLIO_HEADERS or any(low.startswith(h + " ") or low.startswith(h + ":") for h in BIBLIO_HEADERS):
            break
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        key = re.sub(r"\s+", " ", line)
        if key in seen:
            continue
        seen.add(key)
        out.append((section, key))
    return out


def _split_long(p: str) -> list[str]:
    if len(p) <= MAX_CHARS:
        return [p]
    sentences = re.split(r"(?<=[.!?»])(?<![A-ZА-ЯЁ]\.)(?<!ум\.)(?<! г\.)(?<!вв\.)(?<! d\.)(?<! ж\.)\s+", p)
    parts, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) > TARGET_CHARS:
            parts.append(cur.strip())
            cur = ""
        cur += s + " "
    if cur.strip():
        parts.append(cur.strip())
    return parts


def chunk_text(text: str, src: Source) -> list[tuple[str, str, str]]:
    """[(section, text, type)]. Абзацы с преданием не смешиваются с историческими сведениями."""
    chunks, cur, cur_sec, cur_type = [], "", None, None
    prev_intro = False  # предыдущий абзац — вводная фраза к преданию, оканчивающаяся двоеточием
    for section, p in _paragraphs(text):
        for piece in _split_long(p):
            ptype = classify(piece, src)
            if prev_intro and section == cur_sec:
                ptype = "legend"  # текст самого предания после «...мынадай аңыз бар:»
            prev_intro = ptype == "legend" and piece.rstrip().endswith(":")
            if cur:
                flush = section != cur_sec or ptype != cur_type or len(cur) + len(piece) > TARGET_CHARS
                if flush and ptype == cur_type == "legend" and cur.rstrip().endswith(":"):
                    flush = False  # вводная фраза и текст предания остаются одним фрагментом
                if flush:
                    chunks.append((cur_sec or "", cur.strip(), cur_type))
                    cur = ""
            if not cur:
                cur_type = ptype
            cur_sec = section
            cur += piece + "\n"
    if cur.strip():
        chunks.append((cur_sec or "", cur.strip(), cur_type))
    return chunks


def classify(text: str, src: Source) -> str:
    # «легендарный батыр» / «legendary» — эпитет, а не пересказ предания; такие слова не считаем маркером
    low = re.sub(r"(?<!\w)(легендарн\w*|legendary)", " ", text.lower())
    # маркер должен стоять в начале слова: «аңыз» не должно срабатывать на «маңызды»
    if any(re.search(r"(?<!\w)" + re.escape(m.lower()), low) for m in src.legend_markers):
        return "legend"
    return src.default_type


def build_chunks() -> list[Chunk]:
    sources = load_sources()
    chunks: list[Chunk] = []
    for src in sources.values():
        for lang in LANGS:
            path = SOURCES_DIR / f"{src.id}.{lang}.txt"
            if not path.exists():
                continue
            for section, text, ctype in chunk_text(path.read_text(encoding="utf-8"), src):
                chunks.append(Chunk(len(chunks), src.id, lang, section, text, ctype, src.topics))
    return chunks


SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY, ref INTEGER, author TEXT, topics TEXT, license TEXT,
  title_kk TEXT, title_ru TEXT, title_en TEXT, url_kk TEXT, url_ru TEXT, url_en TEXT
);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY, source_id TEXT REFERENCES sources(id), lang TEXT,
  section TEXT, text TEXT, type TEXT, topics TEXT
);
"""


def write_db(chunks: list[Chunk]) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    for s in load_sources().values():
        con.execute(
            "INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (s.id, s.ref, s.author, ",".join(s.topics), s.license,
             s.title.get("kk"), s.title.get("ru"), s.title.get("en"),
             s.url.get("kk"), s.url.get("ru"), s.url.get("en")),
        )
    con.executemany(
        "INSERT INTO chunks VALUES (?,?,?,?,?,?,?)",
        [(c.id, c.source_id, c.lang, c.section, c.text, c.type, ",".join(c.topics)) for c in chunks],
    )
    con.commit()
    con.close()


def read_chunks() -> list[Chunk]:
    con = sqlite3.connect(DB_PATH)
    rows = con.execute("SELECT id, source_id, lang, section, text, type, topics FROM chunks ORDER BY id").fetchall()
    con.close()
    return [Chunk(r[0], r[1], r[2], r[3], r[4], r[5], r[6].split(",")) for r in rows]
