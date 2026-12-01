import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("warm_cache", Path(__file__).resolve().parent.parent / "scripts" / "warm_cache.py")


def test_demo_questions_collected_from_demo_collections_and_example():
    wc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wc)
    items = wc.demo_questions()
    texts = [q for _, _, q in items]
    assert len(items) == len(set(items))
    assert "Қожа Ахмет Ясауи кесенесін кім салдырды?" in texts          # таблица вопросов DEMO.md
    assert "Кто был первым президентом Казахстана?" in texts             # реплика сценария
    assert "Насколько точно?" not in texts and "Миф или факт?" not in texts  # ответы жюри и название игры — не вопросы
    assert {lg for lg, mode, _ in items if mode == "factcheck"} == {"kk", "ru", "en"}  # пример «Проверить текст»
