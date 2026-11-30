"""Импорт выбранных разделов статей Википедии (CC BY-SA 4.0) как источников уровня 3 («энциклопедия»).

Текст берётся дословно через официальный API (plain-text extracts), без правок; сохраняются только
перечисленные разделы. Номер версии статьи (revid) печатается — его стоит записать в PROGRESS.md.
Запуск: python scripts/import_wiki.py
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sources"
sys.stdout.reconfigure(encoding="utf-8")

# id источника -> язык -> (заголовок статьи, [разделы]); "" — вводная часть до первого заголовка
ARTICLES = {
    "wiki_kazakh_khanate": {
        "ru": ("Казахское ханство", ["", "Проблемы датировок", "Образование ханства и борьба за Восточный Дешт-и-Кыпчак",
                                     "Бурундук-хан и Касым-хан", "Хакназар-хан", "Тауекель-хан", "Есим и Турсун",
                                     "Жангир-хан", "Правление Тауке-хана"]),
        "kk": ("Қазақ хандығы", ["", "Керей мен Жәнібек хандар", "Қасым хан кезеңі", "Хақназар хан кезеңі",
                                 "Тәуекел хан кезеңі", "Есім ханның тұсында Қазақ хандығы", "Тәуке хан кезеңі",
                                 "Абылай ханның тұсында Қазақ хандығы"]),
        "en": ("Kazakh Khanate", ["", "Issues with the date of the khanate's establishment", "Formation",
                                  "Burunduk and Kasym", "Haqnazar Khan (1537–1580)", "Tawakkul Khan (1586–1598)",
                                  "Esim Khan and Tursun khan (1598–1628)", "Salqam-Jangir Khan (1629–1652)",
                                  "Tauke Khan (1680–1718)", "Ablai Khan (1771–1781)"]),
    },
    # Саки: только описание народа, расселения, хозяйства, археологии Казахстана и культуры.
    # Не берём пересказы античных сюжетов (Шырак, поход Кира, «котёл скифов»), генетику, индийские/таримские ветви
    # и разделы о «потомках» и топонимах (наиболее спекулятивные части статей).
    "wiki_saka": {
        "ru": ("Саки (племена)", ["", "Группы", "Общие сведения", "Сакские языки. Образ жизни саков и материальная культура",
                                  "Скотоводство", "Коневодство", "Овцеводство", "Верблюдоводство", "История",
                                  "Археологические памятники"]),
        "kk": ("Сақтар", ["", "Атауы", "Қоныстанған жерлері", "Тарихы", "Соғыстары", "Жетісу мен Оңтүстік Қазақстан",
                          "Шығыс Қазақстан", "Орталық Қазақстан", "Батыс Қазақстан", "Ауыл шаруашылығы", "Кәсіпшілігі",
                          "Сақтардың тұрмысы мен шаруашылығына сипаттама", "Сақтардың шаруашылығы", "Саудасы", "Қоғамы",
                          "Мәдениеті", "Қолөнер кәсібі", "Діни нанымдары мен ғұрыптары"]),
        "en": ("Saka", ["", "Identification", "Location", "Origins", "Early history", "Archaeology",
                        "Shilikty/ Baigetobe kurgan (c. 700 BC)", "Eleke Sazy Burial Complex (c. 800-400 BC)",
                        "Berel burial mound (c. 350–300 BC)", "Art", "Clothing", "Warfare"]),
    },
}
# абзацы, которые не берём (сомнительные утверждения без ссылок в самой статье); текст остальных не меняется
EXCLUDE = {("wiki_kazakh_khanate", "kk"): ["Хорасан жерін"]}
# блоки (от строки с началом до строки с концом включительно): фольклор без пометки «предание» не выдаём за факт
EXCLUDE_BLOCKS = {("wiki_kazakh_khanate", "kk"): [("«Ей, Қатаған, хан Тұрсын!", "Есім хан шошып оянған")]}


def drop_blocks(lines: list[str], blocks: list[tuple[str, str]]) -> list[str]:
    out, skip = [], None
    for ln in lines:
        if skip is None:
            skip = next((end for start, end in blocks if ln.startswith(start)), None)
            if skip is None:
                out.append(ln)
                continue
        if skip in ln:
            skip = None
    return out


def fetch(lang: str, title: str) -> tuple[str, int]:
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts|revisions", "rvprop": "ids", "explaintext": 1,
                                "format": "json", "redirects": 1, "titles": title})
    req = urllib.request.Request(f"https://{lang}.wikipedia.org/w/api.php?{q}", headers={"User-Agent": "MuraAI-edu/0.1"})
    page = next(iter(json.load(urllib.request.urlopen(req, timeout=30))["query"]["pages"].values()))
    return page["extract"], page["revisions"][0]["revid"]


def sections(text: str) -> dict[str, list[str]]:
    out, cur = {"": []}, ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("==") and s.endswith("=="):
            cur = s.strip("= ").strip()
            out.setdefault(cur, [])
        elif s:
            out[cur].append(s)
    return out


def main():
    for sid, langs in ARTICLES.items():
        for lang, (title, wanted) in langs.items():
            text, rev = fetch(lang, title)
            secs = sections(text)
            parts = []
            for name in wanted:
                if name not in secs or not secs[name]:
                    raise SystemExit(f"{sid}.{lang}: раздел не найден: {name!r}")
                keep = [ln for ln in drop_blocks(secs[name], EXCLUDE_BLOCKS.get((sid, lang), []))
                        if not any(x in ln for x in EXCLUDE.get((sid, lang), []))]
                parts.append((f"## {name}\n" if name else "") + "\n".join(keep))
            (OUT / f"{sid}.{lang}.txt").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
            print(sid, lang, "revid", rev, sum(len(p) for p in parts), "chars")


if __name__ == "__main__":
    main()
