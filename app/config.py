"""Общие настройки Mura AI. Значения можно переопределить через переменные окружения или файл .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
SOURCES_DIR = DATA_DIR / "sources"
SOURCES_YAML = DATA_DIR / "sources.yaml"
QUEST_YAML = DATA_DIR / "quest.yaml"
GLOSSARY_YAML = DATA_DIR / "glossary.yaml"
INDEX_DIR = DATA_DIR / "index"
DB_PATH = INDEX_DIR / "mura.sqlite"
FAISS_PATH = INDEX_DIR / "chunks.faiss"
CACHE_PATH = DATA_DIR / "cache" / "answers.json"

EMBED_MODEL = os.getenv("MURA_EMBED_MODEL", "intfloat/multilingual-e5-small")
LLM_MODEL = os.getenv("MURA_MODEL", "claude-opus-5-5")
LLM_EFFORT = os.getenv("MURA_EFFORT", "low")  # low | medium | high

TOP_K = int(os.getenv("MURA_TOP_K", "6"))
# Порог сходства e5 (косинус). Ниже него фрагмент считается нерелевантным.
MIN_SCORE = float(os.getenv("MURA_MIN_SCORE", "0.80"))

LANGS = ("kk", "ru", "en")
TOPICS = ("turkestan", "otrar")


def has_api_key() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
