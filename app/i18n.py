"""Тексты интерфейса на трёх языках."""

LANG_LABELS = {"kk": "Қазақша", "ru": "Русский", "en": "English"}

T = {
    "tagline": {
        "kk": "Қазақстан тарихы мен мәдениеті: тексерілетін дереккөздермен",
        "ru": "История и культура Казахстана с проверяемыми источниками",
        "en": "History and culture of Kazakhstan with verifiable sources",
    },
    "language": {"kk": "Тіл", "ru": "Язык", "en": "Language"},
    "topic": {"kk": "Тақырып", "ru": "Тема", "en": "Topic"},
    "topic_all": {"kk": "Барлығы", "ru": "Все темы", "en": "All topics"},
    "topic_turkestan": {"kk": "Түркістан · Ясауи кесенесі", "ru": "Туркестан · мавзолей Ясави", "en": "Turkestan · Yasawi mausoleum"},
    "topic_otrar": {"kk": "Отырар · Арыстанбаб", "ru": "Отрар · Арыстанбаб", "en": "Otrar · Arystan Bab"},
    "tab_chat": {"kk": "Сұрақ қою", "ru": "Задать вопрос", "en": "Ask"},
    "tab_quest": {"kk": "Мини-квест", "ru": "Мини-квест", "en": "Mini-quest"},
    "tab_sources": {"kk": "Дереккөздер", "ru": "Источники", "en": "Sources"},
    "tab_about": {"kk": "Жоба туралы", "ru": "О проекте", "en": "About"},
    "chat_placeholder": {
        "kk": "Сұрағыңызды жазыңыз…",
        "ru": "Задайте вопрос…",
        "en": "Ask a question…",
    },
    "examples": {"kk": "Сұрақ мысалдары", "ru": "Примеры вопросов", "en": "Example questions"},
    "example_qs": {
        "kk": ["Ясауи кесенесін кім салдырды?", "Арыстанбаб пен Ясауиді байланыстыратын аңыз қандай?", "Отырар қаласы қашан пайда болды?"],
        "ru": ["По чьему приказу строили мавзолей Ясави?", "Как легенда связывает Ясави и Арыстанбаба?", "Когда возник Отрар?"],
        "en": ["Who ordered the Yasawi mausoleum to be built?", "How does legend link Yasawi and Arystan Bab?", "When did Otrar emerge?"],
    },
    "searching": {"kk": "Дереккөздерден іздеп жатыр…", "ru": "Ищу в источниках…", "en": "Searching the sources…"},
    "sources_used": {"kk": "Жауаптың негізі", "ru": "Основание ответа", "en": "Basis of the answer"},
    "also_found": {"kk": "Табылған басқа үзінділер", "ru": "Другие найденные фрагменты", "en": "Other retrieved fragments"},
    "open_source": {"kk": "Дереккөзді ашу", "ru": "Открыть источник", "en": "Open source"},
    "type_fact": {"kk": "Дереккөздегі мәлімет", "ru": "Сведения из источника", "en": "Source information"},
    "type_legend": {"kk": "Халық аңызы", "ru": "Народное предание", "en": "Folk legend"},
    "quote": {"kk": "Дәйексөз", "ru": "Цитата", "en": "Quote"},
    "no_answer": {
        "kk": "Mura AI дерекқорында бұл сұраққа жауап жоқ. Қазір пилотта екі тақырып бар: Түркістан (Қожа Ахмет Ясауи кесенесі) және Отырар (Арыстанбаб). Солар туралы сұрап көріңіз.",
        "ru": "В базе Mura AI нет сведений для ответа на этот вопрос. Сейчас в пилоте две темы: Туркестан (мавзолей Ходжи Ахмеда Ясави) и Отрар (Арыстанбаб). Попробуйте спросить о них.",
        "en": "The Mura AI knowledge base has no information to answer this question. The pilot covers two topics: Turkestan (Mausoleum of Khoja Ahmed Yasawi) and Otrar (Arystan Bab). Try asking about them.",
    },
    "offline_note": {
        "kk": "Офлайн режим (ЖИ моделі қосылмаған): сұраққа ең жақын дереккөз үзінділері көрсетілген.",
        "ru": "Офлайн-режим (языковая модель не подключена): показаны наиболее близкие к вопросу фрагменты источников.",
        "en": "Offline mode (language model not connected): showing the source fragments closest to your question.",
    },
    "err_auth": {"kk": "API кілті жарамсыз. .env файлын тексеріңіз.", "ru": "Неверный API-ключ. Проверьте файл .env.", "en": "Invalid API key. Check the .env file."},
    "err_generic": {
        "kk": "Модельге қосылу мүмкін болмады. Төменде табылған үзінділер көрсетілген.",
        "ru": "Не удалось обратиться к модели. Ниже показаны найденные фрагменты.",
        "en": "Could not reach the model. The retrieved fragments are shown below.",
    },
    "verify_ok": {
        "kk": "Жауаптағы барлық күндер мен сандар дереккөз дәйексөздерімен расталды.",
        "ru": "Все даты и числа в ответе подтверждены цитатами из источников.",
        "en": "All dates and numbers in the answer are confirmed by source quotes.",
    },
    "verify_warn": {
        "kk": "Жауаптың {n} бөлігінде дереккөзбен расталмаған күн немесе сан бар (асты сызылған). Оларды дереккөзден тексеріңіз.",
        "ru": "В {n} фрагмент(ах) ответа есть дата или число без подтверждения источником (подчёркнуто). Сверьте их с источником.",
        "en": "{n} part(s) of the answer contain a date or number not confirmed by a source (underlined). Check them against the source.",
    },
    "unverified_tip": {
        "kk": "Дереккөз дәйексөзімен расталмаған",
        "ru": "Не подтверждено цитатой из источника",
        "en": "Not confirmed by a source quote",
    },
    "from_cache": {
        "kk": "Сақталған жауап (бұрын тексерілген, дереккөздер өзгермеген).",
        "ru": "Сохранённый ответ (ранее получен, источники не менялись).",
        "en": "Saved answer (generated earlier; sources unchanged).",
    },
    "truncated": {
        "kk": "Жауап тым ұзын болып, қысқартылды. Сұрақты нақтылап көріңіз.",
        "ru": "Ответ оказался слишком длинным и был обрезан. Попробуйте уточнить вопрос.",
        "en": "The answer was too long and was cut off. Try a more specific question.",
    },
    "clear": {"kk": "Диалогты тазалау", "ru": "Очистить диалог", "en": "Clear chat"},
    "mode_llm": {"kk": "Модель", "ru": "Модель", "en": "Model"},
    "mode_offline": {"kk": "Офлайн режим (кілт жоқ)", "ru": "Офлайн-режим (нет ключа)", "en": "Offline mode (no key)"},
    "check": {"kk": "Тексеру", "ru": "Проверить", "en": "Check"},
    "correct": {"kk": "Дұрыс!", "ru": "Верно!", "en": "Correct!"},
    "wrong": {"kk": "Дұрыс емес. Дереккөзді қараңыз:", "ru": "Неверно. Посмотрите, что говорит источник:", "en": "Not quite. Here is what the source says:"},
    "evidence": {"kk": "Растайтын үзінді", "ru": "Подтверждающий фрагмент", "en": "Supporting fragment"},
    "task": {"kk": "Тапсырма", "ru": "Задание", "en": "Task"},
    "score": {"kk": "Нәтиже", "ru": "Результат", "en": "Score"},
    "restart": {"kk": "Қайта бастау", "ru": "Начать заново", "en": "Restart"},
    "quest_done": {
        "kk": "Квест аяқталды! Енді «Сұрақ қою» бетінде өз сұрағыңызды қойып көріңіз.",
        "ru": "Квест пройден! Теперь задайте свой вопрос во вкладке «Задать вопрос».",
        "en": "Quest complete! Now try your own question in the “Ask” tab.",
    },
    "fragments": {"kk": "үзінді", "ru": "фрагментов", "en": "fragments"},
    "filter_type": {"kk": "Мәлімет түрі", "ru": "Тип сведений", "en": "Material type"},
    "accessed": {"kk": "Қаралған күні: 30.11.2026", "ru": "Дата обращения: 30.11.2026", "en": "Accessed: 30.11.2026"},
}


def t(key: str, lang: str):
    return T[key][lang]

# Тексты новых разделов (проверка факта, карта, игра, база наследия) — в отдельном файле
from app.i18n_extra import NEW as _NEW  # noqa: E402

T.update(_NEW)
