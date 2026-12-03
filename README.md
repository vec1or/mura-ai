# Mura AI

**Ask history — get the evidence.** A multilingual AI guide to the history and culture of Kazakhstan that backs every claim with a verbatim quote from a trustworthy source.

**Live demo:** https://mura-ai-production.up.railway.app

| | |
|---|---|
| Event | ITFest 2026 · History & Culture in Motion |
| Author | Kalzhan Danial Bakhytuly, Astana IT University |
| Languages | Kazakh, Russian, English |
| Sources | 182 documents, 4,242 fragments, each labelled fact or legend |
| Quality | 105 automated tests; retrieval finds the right source for 31 of 31 questions in each language |

## Contents

1. [The problem](#the-problem)
2. [Features](#features)
3. [How it works](#how-it-works)
4. [Sources](#sources)
5. [Running locally](#running-locally)
6. [Deployment](#deployment)
7. [Quality checks](#quality-checks)
8. [Use of generative AI](#use-of-generative-ai)

## The problem

General-purpose chatbots answer questions about Kazakh history confidently, but their answers cannot be checked. They mix up namesakes, present disputed dates as settled and retell legends as facts.

Mura AI answers **only** from retrieved fragments of its source library:

- each sentence carries a footnote that opens the exact quote, its reliability tier, author and a link to the original;
- if the sources do not cover a question, Mura AI says so instead of inventing an answer.

## Features

### Ask a question

- Answers are grounded with the Claude Citations API.
- Dates and numbers in the answer are checked automatically against the cited quotes; unconfirmed ones are flagged with ⚠.
- An answer follows the language of the question. Switching the site language rebuilds the answer in that language.
- When a quote comes from a source in another language, Mura AI shows the publisher's own translation of the same sentence. If the publisher has none, it shows a clearly labelled Mura AI translation. The original is always one click away.

### Fact-check a text

Paste a chatbot answer, exam notes or a social media post. Mura AI splits it into claims and marks each one:

| Mark | Meaning |
|---|---|
| ✅ | supported by a source |
| ❌ | contradicted by a source |
| 🟠 | a legend, not a fact |
| ❔ | not in the sources |

Each verdict comes with its quote, and the whole text gets a reliability score.

### Disputed points of history

Where historians disagree, every position is shown with its quote instead of picking a "correct" one. Examples:

- the Battle of Bulanty: 1727, 1728 or 1721;
- the founding of the Kazakh Khanate: 1465, 1470–71 or 1458;
- the Anyrakay battle;
- the reigns of Tauke, Kasym and Yesim;
- the "namesake trap": two different khans called Abulkhair.

### Time machine map

Built with Leaflet. It shows:

- 161 monuments, placed by coordinates from the Margulan Institute of Archaeology;
- finds from each era;
- state borders from the Cliopatria dataset, only for eras that agree with our sources;
- historical routes and atlas-style labels.

### Games and sharing

- **"Myth or fact?"** and the quest **"A journey across the Great Steppe"**. Every answer reveals the evidence from a source, and there is a leaderboard.
- **Share card.** Any answer can be saved as an image with the verdict and quote, in the answer's language, or copied as text with source links.

### Also

- **Source library:** every document with its reliability tier, author, licence, languages and number of fragments.
- **Term tooltips:** underlined terms explain their meaning in the current language.
- **Offline mode:** saved answers, disputes, the library and language switching work without internet. A new question still shows the retrieved quotes.

## How it works

Mura AI is a retrieval-augmented generation (RAG) system.

```
data/sources/*.txt ─► fragments + fact/legend label ─► SQLite ─► multilingual-e5-small ─► FAISS
Question ─► kk/ru/en term dictionary + semantic and lexical search ─► fragments ─►
          Claude (Citations API) ─► answer with footnotes ─► date/number check against quotes ─► cache
```

| Step | What happens | Technology |
|---|---|---|
| 1. Question | Asked in Kazakh, Russian or English | FastAPI, streaming answers (NDJSON) |
| 2. Search | Finds fragments by meaning, across languages | `intfloat/multilingual-e5-small` + FAISS, term dictionary, lexical boost for rare names |
| 3. Answer | Written only from the found fragments, every sentence cited | Claude (`claude-opus-5-5`) with the Citations API |
| 4. Check | Dates and numbers compared with the quotes | Python, no AI |

### Stack

| Part | Technology |
|---|---|
| Server and API | Python, FastAPI (`app/server.py`) |
| Frontend | Plain HTML/JS, no build step (`static/`); Leaflet map |
| Storage | SQLite (fragments, leaderboard), JSON answer cache |

### Key modules

| File | Role |
|---|---|
| `app/retriever.py` | Hybrid search across the three languages |
| `app/llm.py` | Grounded generation with citations |
| `app/verify.py` | Checks dates and numbers against quotes |
| `app/cache.py` | Saved answers |
| `app/limits.py` | Rate limits that protect the API budget |
| `app/lang.py` | Language detection |

## Sources

### Reliability tiers

| Tier | Sources | Count |
|---|---|---|
| 1 | UNESCO World Heritage and Intangible Cultural Heritage | 18 |
| 2 | Scientific and museum institutions: Margulan Institute of Archaeology (Archaeology.kz), Otrar State Archaeological Museum-Reserve, peer-reviewed articles | 162 |
| 3 | Encyclopedia (Wikipedia, supporting role, always labelled) | 2 |

Every fragment is labelled as **fact** or **legend**, so folk legends are never presented as facts. When sources disagree, the model relies on tiers 1–2.

### Sources and licences

1. **UNESCO** World Heritage, CC-BY-SA IGO 3.0:
   - Mausoleum of Khoja Ahmed Yasawi;
   - Silk Roads: the Chang'an–Tianshan Corridor;
   - Petroglyphs of Tanbaly (Tamgaly);
   - Rock Mosques and Associated Sacred Sites of Mangystau (2026).

   Also 14 Intangible Cultural Heritage elements involving Kazakhstan.
2. **Margulan Institute of Archaeology**, Archaeology.kz catalogue: monument descriptions with authors and publication ("Geography of Sacred Places of Kazakhstan", 2017). Collected with `scripts/fetch_archaeology.py`.
3. **Otrar State Archaeological Museum-Reserve**: Arystan Bab.
4. **Peer-reviewed article** (CC BY): Bilyalova G. A., "Some aspects of the history of the formation of the Kazakh Khanate", *Peoples and Religions of Eurasia*, 2018, DOI 10.14258/nreur(2018)1-01. Imported with `scripts/import_cyberleninka.py`.
5. **Wikipedia** (CC BY-SA 4.0, tier 3): "Kazakh Khanate" and "Saka" in kk/ru/en, selected sections verbatim. Imported with `scripts/import_wiki.py`.
6. **State borders**: Cliopatria, Seshat Global History Databank (CC BY 4.0; *Scientific Data*, 2025, doi:10.1038/s41597-025-04516-9). Processed with `scripts/check_cliopatria.py`, `scripts/build_borders_cliopatria.py` and `static/borders/SOURCE.txt`.

Textbooks without a licence are not used.

### Archaeology.kz texts

The catalogue texts are **not stored in this repository**, because the site states "All rights reserved". The live demo quotes them with the author's name and a link to each original page. To build them locally:

```powershell
.venv\Scripts\python scripts\fetch_archaeology.py catalog
.venv\Scripts\python scripts\fetch_archaeology.py details
.venv\Scripts\python scripts\fetch_archaeology.py select
.venv\Scripts\python scripts\build_index.py
```

## Running locally

Windows / PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env        # put your ANTHROPIC_API_KEY into .env
.venv\Scripts\python scripts\build_index.py
.venv\Scripts\python -m uvicorn app.server:app --port 8000    # http://localhost:8000
```

On macOS or Linux, use `.venv/bin/` instead of `.venv\Scripts\`. Loading the search model takes 30–60 seconds on first start.

Without an API key the app runs in **offline mode**: saved answers work in full, and new questions show the retrieved source fragments without a generated answer.

### Docker

```powershell
docker build -t mura-ai .
docker run -p 8000:8000 --env-file .env mura-ai
```

### Protecting the API budget

Saved answers cost nothing. New questions are rate-limited in `app/limits.py`:

| Variable | Default | Meaning |
|---|---|---|
| `MURA_PER_IP_PER_MIN` | 6 | New questions per minute from one address |
| `MURA_DAILY_LLM_LIMIT` | 300 | New questions per day for the whole site; `0` means no limit |

When a limit is reached, Mura AI shows the retrieved source fragments instead of a generated answer.

- `scripts\warm_cache.py` pre-answers popular questions. Without flags it is a free dry run that lists what is missing; with `--yes` it makes paid API calls.
- `scripts\audit_cache.py` audits saved answers.

## Deployment

The live demo runs on [Railway](https://railway.com) from the `Dockerfile` (about 1 GB of memory is needed). The container runs as a non-root user with uid 1000.

`scripts/make_space.py` assembles a deploy folder from the repository plus the locally built Archaeology.kz texts and saved answers:

```powershell
.venv\Scripts\python scripts\make_space.py ..\mura-space
cd ..\mura-space
railway up --no-gitignore
```

Set `ANTHROPIC_API_KEY` in the hosting settings to enable generated answers for new questions; without it the site stays free to run.

## Quality checks

```powershell
.venv\Scripts\python -m pytest -q                                # 105 automated tests
.venv\Scripts\python scripts\eval.py --retrieval                 # retrieval, main set (free)
.venv\Scripts\python scripts\eval.py --retrieval --set parallel  # the same questions in kk/ru/en
.venv\Scripts\python scripts\eval_factcheck.py                   # fact-check: are refutations found?
```

The tests also verify that every quote in the curated claim registry (`data/claims.yaml`) appears verbatim in its source text.

## Use of generative AI

| Tool | How it was used |
|---|---|
| ChatGPT | Helped structure the concept and the presentation |
| Claude Code | Used to write the code |
| Claude, inside the app | Phrases answers only from the retrieved fragments |

The author selects the sources, labels legends and checks the meaning of claims and the translations. No historical facts are generated: every claim comes from a cited source.
