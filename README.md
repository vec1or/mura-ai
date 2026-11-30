# Mura AI

Многоязычный ИИ-гид по истории и культуре Казахстана **с проверяемыми источниками**.
Проект для ITFest 2026 · History & Culture in Motion. Автор: Қалжан Даниал Бахытұлы.

- 3 языка интерфейса и ответов: қазақша, русский, English
- **Задать вопрос** — ответ только по источникам, каждое утверждение со сноской на дословную цитату; даты и числа автоматически сверяются с цитатами
- **Проверить факт** — вставьте текст (например, ответ ChatGPT): каждое утверждение получает вердикт ✅ подтверждается / ❌ противоречит / 🟠 предание / ❔ нет в источниках — с цитатой
- **Карта наследия** — памятники по координатам из источников, ползунок «машина времени» по векам, клик → рассказ по источнику
- **Миф или факт?** — игра для аудитории с доказательством из источника после каждого ответа
- **Мини-квест** «Путь паломника» и **База наследия** с фильтрами по региону и уровню надёжности
- Уровни надёжности источников: 1 — ЮНЕСКО; 2 — научные и музейные учреждения РК; 3 — энциклопедии
- «Сведения из источника» и «народное предание» размечены и показаны раздельно; если ответа в базе нет — Mura AI прямо говорит об этом

## Архитектура (RAG)

```
data/sources/*.txt  ──►  разбиение на фрагменты + метка типа (fact / legend)  ──►  SQLite
                                            │
                                            └──►  multilingual-e5-small  ──►  FAISS
Вопрос ──► e5 + FAISS (top-6, фильтр темы, порог) ──► Claude + Citations API ──► ответ со сносками
```

| Компонент | Технология |
|---|---|
| Интерфейс | Python + Streamlit |
| Смысловой поиск | `intfloat/multilingual-e5-small` + FAISS |
| Языковая модель | Claude (`claude-opus-5-5`) через Anthropic API, Citations API |
| Хранилище | SQLite: источники, фрагменты, редакторские метки |
| Запуск | Docker |

Код: `app/corpus.py` (корпус, SQLite), `app/retriever.py` (поиск), `app/llm.py` (Claude, цитаты),
`app/main.py` (интерфейс), `scripts/build_index.py` (сборка базы), `scripts/eval.py` (проверка на 30 запросах).

## Запуск локально (Windows / PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env        # затем вставьте ANTHROPIC_API_KEY в .env
.venv\Scripts\python scripts\build_index.py
.venv\Scripts\python -m uvicorn app.server:app --port 8000   # новый веб-интерфейс: http://localhost:8000
```

Старый интерфейс на Streamlit (`app/main.py`) сохранён как резерв: `.venv\Scripts\streamlit run app\main.py`.

Без ключа приложение работает в **офлайн-режиме**: показывает найденные фрагменты источников без генерации ответа.

## Docker

```powershell
docker build -t mura-ai .
docker run -p 8501:8501 --env-file .env mura-ai
```

## Проверка качества

```powershell
.venv\Scripts\python scripts\eval.py --retrieval   # только поиск, бесплатно
.venv\Scripts\python scripts\eval.py               # с ответами Claude (~30 запросов к API)
```

Отчёт: `eval_results/report.md`. 30 запросов: по 10 на каждом языке (обычные вопросы, предания, вопросы вне базы).

## Как добавить материал

1. Положите текст в `data/sources/<id>.<lang>.txt` (заголовки разделов — строки `## ...`).
2. Опишите источник в `data/sources.yaml` (автор, ссылки, тема, слова-маркеры преданий).
3. Пересоберите базу: `python scripts/build_index.py`.

## Источники

1. UNESCO World Heritage Centre. Mausoleum of Khoja Ahmed Yasawi. https://whc.unesco.org/en/list/1103/ (описание по лицензии CC-BY-SA IGO 3.0)
2. Байпаков К. М. Отрар и Отрарский оазис. Archaeology.kz. https://archaeology.kz/ru/heritages/244-otyrar-zhane-otyrar-alqaby
3. Ёлгин Ю. А. Мавзолей-мечеть Арыстан Баб. Archaeology.kz. https://archaeology.kz/ru/heritages/217-arystan-bab-kesene-meshiti
4. Музей-заповедник «Отырар». Арыстан баб. https://otyrar-museum.kz/pages/arystanbab.html
5. UNESCO World Heritage Centre. Silk Roads: the Routes Network of Chang'an-Tianshan Corridor. https://whc.unesco.org/en/list/1442/ (CC-BY-SA IGO 3.0)
6. Каталог памятников Archaeology.kz (Институт археологии им. А. Х. Маргулана) — описания выбранных памятников с авторами и изданием; собраны `scripts/fetch_archaeology.py` (реестр `data/sources_archaeology.yaml`).
7. UNESCO Intangible Cultural Heritage — 14 элементов с участием Казахстана (Коркыт ата, айтыс, домбровый кюй, юрта, Наурыз, асыки и др.), `data/sources_unesco_ich.yaml`.

**Тексты каталога Archaeology.kz не хранятся в репозитории** (на сайте указано «Все права защищены»). Чтобы собрать их локально:

```powershell
.venv\Scripts\python scriptsetch_archaeology.py catalog
.venv\Scripts\python scriptsetch_archaeology.py details
.venv\Scripts\python scriptsetch_archaeology.py select
.venv\Scripts\python scriptsuild_index.py
```

Перед публичным использованием рекомендуется получить письменное разрешение Института археологии им. А. Х. Маргулана.

Учебники с okulyk.kz в базу не включены: это сторонний агрегатор без лицензии на переиспользование текстов издательств.

Дата обращения: 30.11.2026. Материалы Archaeology.kz — по изданию «География сакральных мест Казахстана» (Институт археологии им. А. Х. Маргулана, 2017).
В русской версии страницы музея «Отырар» исправлены опечатки сайта (латинские буквы внутри кириллических слов).

## Применение генеративного ИИ

ChatGPT помог структурировать концепцию и презентацию. Код прототипа написан с помощью Claude Code. В самом приложении Claude формулирует ответы только по найденным фрагментам; отбор источников, разметку преданий, смысл утверждений и перевод проверяет автор.
