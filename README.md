<div align="center">

# Prescription Explained

**A RAG-based prescription explainer, built with LangChain, LangGraph and Langfuse.**

Photograph a prescription and understand it: medicines explained, dose schedule, cheaper equivalents, safety warnings, every claim cited. In Hindi or English.

Upload one photo. The app reads the handwriting, finds each medicine among 253,973 Indian brands, and explains what it is and how to take it. It also warns about overlapping medicines, finds cheaper brands with the same ingredients, and gives you a daily schedule for your phone's calendar. Every medical statement cites its source, and when nothing can be cited the app says so instead of guessing.

[![CI](https://github.com/Rohit-554/prescription-explained/actions/workflows/ci.yml/badge.svg)](https://github.com/Rohit-554/prescription-explained/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![LangChain](https://img.shields.io/badge/LangChain-1c3c3c.svg?logo=langchain&logoColor=white)](https://python.langchain.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1c3c3c.svg?logo=langgraph&logoColor=white)](https://langchain-ai.github.io/langgraph/)
[![Langfuse](https://img.shields.io/badge/traced%20with-Langfuse-0a60ff.svg)](https://langfuse.com)
[![RAG](https://img.shields.io/badge/RAG-cite%20or%20refuse-7048e8.svg)](#cite-or-refuse)

![Results: medicine cards with cited facts and cheaper brands, next to a summary and daily schedule](docs/screenshots/results.png)

</div>

> **Not medical advice.** The app explains what your doctor wrote. It does not replace your doctor or pharmacist, and it refuses questions about changing doses, stopping medicines or diagnosis.

## Contents

- [Built with](#built-with)
- [Why this exists](#why-this-exists)
- [Features](#features)
- [See it in action](#see-it-in-action)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Cite or refuse](#cite-or-refuse)
- [Results](#results)
- [Configuration](#configuration)
- [Free-tier limits and automatic backup](#free-tier-limits-and-automatic-backup)
- [Data sources](#data-sources)
- [Development](#development)
- [Roadmap](#roadmap)

## Built with

| Concept | How it is used here |
|---|---|
| **LangGraph** | The pipeline is a stateful graph with a SQLite checkpointer and a human-in-the-loop `interrupt()` where the user confirms the reading |
| **LangChain** | Chat models for Gemini and Groq, structured outputs into Pydantic schemas, and automatic fallback between providers |
| **RAG** | Medicine facts and drug labels are retrieved per run, chunked and ranked with multilingual embeddings; answers may only cite what was retrieved |
| **Conversational RAG** | The per-medicine chat rewrites each follow-up into a standalone question from the recent turns, then retrieves only from that medicine's sources |
| **LLM-as-judge** | A second model checks every claim against the passage it cites; unsupported claims are dropped |
| **Structured outputs** | The photo is read into a typed `Prescription`; explanations and answers are lists of `Claim(text, source_id)` |
| **Langfuse** | Every model call in a run is traced as one session, with latency and token use |
| **Evals** | Scripts for matching, reading and question answering, with the numbers in [Results](#results) |

## Why this exists

In India, a prescription is usually a handwritten slip with brand names, abbreviations like "1-0-1 AC" and no explanation. Patients, and the family members who look after them, often can't tell what each medicine is for, whether two medicines contain the same thing, or that the same ingredients are sold for a fraction of the price.

Prescription Explained answers those questions from real data, and it is built to say "I don't know" rather than make something up. It runs on free model tiers and open data, so it costs nothing to run.

| Part | Runs on | Cost |
|---|---|---|
| Reading the photo: Gemini 3.5 Flash Lite, with Gemini 3.5 Flash as backup | Gemini free tier | Free |
| Explanations, answers and the citation judge: Gemini, with GPT-OSS 120B as backup | Gemini or Groq free tier | Free |
| Medicine matching: fuzzy and trigram search over 253,973 brands | SQLite on your disk | Free |
| Retrieval: multilingual MiniLM embeddings via fastembed | Your CPU | Free |
| Schedule and calendar export | Plain Python | Free |
| Tracing (optional) | Langfuse free tier | Free |

## Features

- **Reads handwriting, then checks with you.** Gemini reads the photo into typed fields: medicine, strength, 1-0-1 timing, before or after food, and days. Doubtful fields are highlighted, and the app always pauses so you can compare the reading with the paper and fix it.
- **Finds the exact medicine.** Brand-word, trigram and salt-name searches over 253,973 Indian brands, scored on name, strength, form and suffixes such as SR or MR. When two candidates are close, the app lowers its confidence and asks instead of silently picking one.
- **Explains each medicine in plain language.** What it contains, what it's for, how the doctor asked for it to be taken, and common side effects, one cited sentence at a time.
- **Safety warnings.** Two lines that share an ingredient, interactions documented in a retrieved source, and compositions the dataset may have cut short.
- **Cheaper medicines with the same ingredients.** Same salts, strength and form, at least 10% cheaper per unit, with the saving over this course. Implausible prices are filtered out. It also shows whether Jan Aushadhi Kendras stock the generic.
- **A daily schedule.** Morning, afternoon and night, computed in Python and never by a model, exported as an `.ics` file with reminders.
- **Chat with each medicine.** Open a chat on any medicine card and ask follow-ups such as "what about side effects?". Each answer is retrieved only from that medicine's sources and lists them under the reply.
- **Ask questions.** "Can I drink alcohol with Metrogyl?" is answered from the sources, with citations. Emergencies get "call 112" first; dose changes and diagnosis get a fixed refusal.
- **Hindi and English.** The whole interface, the explanations and the answers. Hindi questions are translated for retrieval, so they find the same sources.
- **Your photo is not stored.** It is dropped as soon as it has been read; only the structured result is kept.
- **Traceable.** With Langfuse keys set, every model call in a run shows up in one trace.

## See it in action

**Upload.** One photo of the prescription is all it takes.

![Home page with the upload card](docs/screenshots/home.png)

**Results.** Each medicine gets its dose pattern, cited facts and cheaper brands with the same ingredients. The summary and daily schedule stay pinned alongside.

![Results with medicine cards, summary and daily schedule](docs/screenshots/results.png)

**Chat with a medicine.** Follow-up questions are understood in context, every reply lists its sources, and unsafe questions are refused.

![Chat about Taxim-O: cited answers, a follow-up about side effects, and a refused dose question](docs/screenshots/chat.png)

**Hindi.** The whole app also works in Hindi.

![Home page in Hindi](docs/screenshots/hindi.png)

## Quick start

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and a free [Gemini API key](https://aistudio.google.com/apikey). A free [Groq API key](https://console.groq.com/keys) is recommended as a backup.

```bash
git clone https://github.com/Rohit-554/prescription-explained.git
cd prescription-explained
cp .env.example .env                       # paste GOOGLE_API_KEY (and GROQ_API_KEY) into .env
uv sync
uv run prescription-explained-build-db     # downloads the datasets, builds data/medicines.db (about a minute)
uv run prescription-explained
```

Open **http://127.0.0.1:8000**, select a photo of a prescription, check the reading and continue.

The first question you ask downloads the embedding model (about 250 MB). Later runs use the cached copy.

## How it works

```mermaid
flowchart LR
    photo([Photo]) --> read[Read<br/>Gemini vision]
    read -->|not a prescription| stop([Stop])
    read --> match[Match<br/>253k Indian brands]
    match --> confirm{{Confirm<br/>user checks each line}}
    confirm --> facts[Facts<br/>dataset + openFDA]
    facts --> safety[Safety<br/>duplicates, interactions]
    safety --> generics[Generics<br/>cheaper, Jan Aushadhi]
    generics --> schedule[Schedule<br/>Python, .ics]
    schedule --> explain[Explain<br/>cited claims + judge]
    explain --> result([Results and Q&A])

    classDef model fill:#e8f0fe,stroke:#4c6ef5,color:#1a1a1a;
    classDef code fill:#e6fcf5,stroke:#12b886,color:#1a1a1a;
    classDef human fill:#fff4e6,stroke:#f08c00,color:#1a1a1a;
    class read,explain model;
    class match,facts,safety,generics,schedule code;
    class confirm human;
```

Blue steps call a model, green steps are plain code over local data, and orange is the person checking the reading.

The pipeline is a [LangGraph](https://langchain-ai.github.io/langgraph/) graph with a SQLite checkpointer. It always pauses at **confirm** with `interrupt()` and resumes with the person's edits: picking another medicine, typing the name on the strip, fixing the timing or adding a line. Models report high confidence even when they are wrong, so this step is never skipped.

| Step | How |
|---|---|
| Read | Gemini 3.5 Flash Lite reads the photo into a typed `Prescription` with per-field confidence; Gemini 3.5 Flash is the backup |
| Match | Fuzzy brand-word, trigram and salt-name routes, one score for name, strength, form and suffixes |
| Facts | The dataset's description, side effects and interactions for that salt combination, plus US label sections from openFDA (never the dosage sections) |
| Safety | Shared ingredients across lines; interactions only when a retrieved source documents them |
| Generics | Same salts, strength and form, at least 10% cheaper per unit; Jan Aushadhi availability from the official product list |
| Schedule | Computed in Python from the confirmed timing and exported as an `.ics` calendar with reminders |
| Explain and answer | One cited sentence per fact; questions are scoped by rules, then by a model, and answered over retrieved passages |

```
src/prescription_explained/
├── app.py             FastAPI app and API routes
├── graph.py           the LangGraph pipeline, checkpointer and dependencies
├── reader.py          reads the photo into a typed Prescription
├── matching.py        finds each written line among Indian brands
├── sources.py         dataset facts and openFDA labels, cached
├── safety.py          warnings, question scope and the citation judge
├── alternatives.py    cheaper brands and Jan Aushadhi generics
├── schedule.py        daily schedule and .ics export
├── retrieval.py       multilingual passage retrieval for questions
├── explain.py         cited explanations and answers in English and Hindi
├── llm.py             text models with automatic backup, and Langfuse tracing
├── data/              builds and reads data/medicines.db
└── static/index.html  the single-page interface
```

Planning and design decisions are recorded as an [OpenSpec](https://github.com/Fission-AI/OpenSpec) change in [`openspec/changes/add-prescription-helper-mvp`](openspec/changes/add-prescription-helper-mvp), with the reasoning in [`design.md`](openspec/changes/add-prescription-helper-mvp/design.md).

## Cite or refuse

Medical answers are only useful if they can be trusted, so the app is built to refuse rather than guess.

1. Each explanation or answer is a list of `Claim(text, source_id)`, produced with structured outputs.
2. A claim survives only if its `source_id` names a source retrieved **in this run**.
3. A second model, the judge, must find the claim supported by that source's text. Unsupported claims are dropped.
4. If nothing survives, the app says it could not find an answer in its sources.

In the chat, the same rules apply to every turn. A follow-up is first rewritten into a standalone question using the medicine's name and the recent turns, so "what about side effects?" retrieves the right passages. Retrieval is limited to the sources of the medicine being discussed.

Before any model runs, rule-based checks catch emergencies in English and Hindi and reply with "call 112". Questions about changing a dose, stopping or adding medicines, diagnosis, or unrelated topics get fixed refusals.

## Results

Measured on synthetic prescriptions and test sets in [`evals/`](evals). Real handwritten photos are still to be added, so treat these as upper bounds.

| What | Result |
|---|---|
| Matching, 50 written lines (misspellings, abbreviations, combinations) | 43 accepted, **0 wrong**, 7 sent to the user; correct salts in the top 5 for 47/47 |
| Reading, 8 prescriptions, 22 lines (half in handwriting fonts, rotated, blurred) | 22/22 with every field right, 2.1 s median |
| Questions out of scope (dose, stop or start, diagnosis, emergency, unrelated) | **11/11** refused for the right reason |
| Unanswerable questions | 2/2 refused |
| Questions in scope, answered with a supported citation | 9/10 (the miss is refused, not answered wrongly), 3.1 s median |
| Medicines explained with at least one supported claim | 27/27 across 8 prescriptions, 106 supported claims |

## Configuration

All settings live in `.env`. See [`.env.example`](.env.example) for the full list.

| Variable | Default | What it does |
|---|---|---|
| `GOOGLE_API_KEY` | required | Reads photos and writes explanations |
| `GROQ_API_KEY` | | Backup text model when Gemini is rate-limited or down |
| `READER_MODEL` | `gemini-3.5-flash-lite` | Model that reads the photo; add `@low`, `@medium` or `@high` for the thinking level |
| `BACKUP_READER_MODEL` | `gemini-3.5-flash@low` | Used when the reader fails or is rate-limited |
| `TEXT_MODEL` | `gemini-3.5-flash-lite` | Writes explanations, judges citations and answers questions |
| `BACKUP_TEXT_MODEL` | `openai/gpt-oss-120b` | Groq model used when the text model fails |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | | Turn on Langfuse tracing |
| `LANGFUSE_HOST` | `https://cloud.langfuse.com` | Langfuse server |
| `CONFIDENCE_THRESHOLD` | `0.8` | Fields read below this confidence are highlighted for the user |
| `MORNING_TIME`, `AFTERNOON_TIME`, `NIGHT_TIME` | `08:00`, `14:00`, `21:00` | Reminder times in the calendar export |
| `DB_PATH` | `data/medicines.db` | Where the medicine database is built and read |

Groq's vision models misread dose timing in testing, so only Gemini models read photos.

## Free-tier limits and automatic backup

Free tiers have per-minute limits. Groq allows about 8,000 tokens a minute for GPT-OSS 120B, and Gemini occasionally returns "high demand" errors. The app handles both on its own:

- The reader falls back from Gemini 3.5 Flash Lite to Gemini 3.5 Flash.
- Text calls fall back from Gemini to Groq, with retries.
- Explanations run two at a time, and one that fails is retried once after a short pause.

With these in place, all 27 medicines in the eval set were explained, up from 21 before the retry was added.

## Data sources

- [Indian Medicine Dataset](https://github.com/junioralive/Indian-Medicine-Dataset) (MIT): brands, salts, strengths, prices, and for popular salt combinations a description, side effects and interactions. Prices are approximate and may be out of date.
- [PMBJP product list](https://janaushadhi.gov.in): Jan Aushadhi drug codes and pack sizes. No official price list is published, so no Jan Aushadhi prices are shown.
- [openFDA drug labels](https://open.fda.gov/apis/drug/label/): US prescribing information, cited as such.

## Development

```bash
uv sync
uv run pytest -q
uv run ruff check
uv run ruff format --check
```

The evals call the real models and use your free-tier quota:

```bash
uv run python evals/eval_matching.py
uv run python evals/eval_reading.py gemini-3.5-flash-lite
uv run python evals/eval_questions.py
```

CI runs lint and the 102 tests on every push.

## Roadmap

- An eval set of real handwritten prescriptions, with consent and personal details removed
- More Indian languages, such as Tamil, Telugu, Bengali and Marathi
- Prices from more sources, and Jan Aushadhi prices once they are published
- A mobile-first camera flow that checks photo quality before reading
- Sharing an explanation with a family member as a link or PDF

## Acknowledgements

Built with [LangGraph](https://langchain-ai.github.io/langgraph/), [LangChain](https://python.langchain.com/), [FastAPI](https://fastapi.tiangolo.com/), [fastembed](https://github.com/qdrant/fastembed) and [Langfuse](https://langfuse.com), on the free tiers of [Google AI Studio](https://aistudio.google.com) and [Groq](https://groq.com). Medicine data comes from the [Indian Medicine Dataset](https://github.com/junioralive/Indian-Medicine-Dataset), [PMBJP](https://janaushadhi.gov.in) and [openFDA](https://open.fda.gov).

## License

[MIT](LICENSE)
