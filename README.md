# Prescription Explained

**Prescription reader and medicine explainer for India.**

Photograph a doctor's prescription and understand it, in Hindi or English:

- **what each medicine is** and how the doctor asked for it to be taken,
- **warnings** when two medicines share an ingredient or are documented to interact,
- **cheaper medicines with the same ingredients**, and whether Jan Aushadhi Kendras stock it,
- **a daily schedule** you can add to your phone's calendar,
- **answers to questions** such as "Can I drink alcohol with Metrogyl?".

Every medical statement cites the source it came from. Statements a second model cannot find in that source are dropped, and when nothing is left, the app says so instead of guessing.

**Not medical advice.** The app explains what your doctor wrote. It does not replace your doctor or pharmacist, and it refuses questions about changing doses, stopping medicines or diagnosis.

## Screenshots

**Upload.** One photo of the prescription is all it takes.

![Home page with the upload card](docs/screenshots/home.png)

**Results.** Each medicine gets its dose pattern, cited facts and cheaper brands with the same ingredients. A summary and daily schedule sit alongside.

![Results with medicine cards, summary and daily schedule](docs/screenshots/results.png)

**Hindi.** The whole app also works in Hindi.

![Home page in Hindi](docs/screenshots/hindi.png)

## How it works

```
photo ─▶ read ─▶ match ─▶ confirm ─▶ facts ─▶ safety ─▶ generics ─▶ schedule ─▶ explain
         Gemini   253k      the user   dataset +  duplicates  same salts,   plain       cited claims,
         vision   Indian    checks     US labels  and         cheaper,      Python,     checked by a
                  brands    every line (openFDA)  interactions Jan Aushadhi  .ics        support judge
```

The pipeline is a [LangGraph](https://langchain-ai.github.io/langgraph/) graph with a SQLite checkpointer. It always pauses at `confirm`: the user compares the reading with the paper, with doubtful fields highlighted, and can pick another medicine, type the name on the strip, fix the timing or add a line. Models report high confidence even when they are wrong, so this step is never skipped.

| Step | How |
|---|---|
| Read | Gemini 3.5 Flash Lite reads the photo into a typed `Prescription` (dose, 1-0-1 timing, food, days, per-field confidence); Gemini 3.5 Flash is the backup |
| Match | Fuzzy brand-word, trigram and salt-name routes over 253,973 Indian brands, one score for name, strength, form and suffixes; close rivals lower confidence |
| Facts | The dataset's description, side effects and interactions for that salt combination, plus US label sections from openFDA (never the dosage sections) |
| Safety | Shared ingredients across lines; interactions only when a retrieved source documents them; compositions the dataset may have cut short are flagged |
| Generics | Same salts, strength and form, at least 10% cheaper per unit, with the saving for this course; Jan Aushadhi availability from the official product list |
| Schedule | Computed in Python from the confirmed timing, never by a model, and exported as an `.ics` calendar with reminders |
| Explain and answer | One cited sentence per fact. Questions are scoped by rules, then by a model; Hindi questions are translated for retrieval over multilingual embeddings |

### Cite or refuse

Each explanation or answer is a list of `Claim(text, source_id)`. A claim survives only if its `source_id` names a source retrieved in this run **and** a judge model finds the claim supported by that source's text. Emergencies (in English or Hindi) get "call 112" before any model runs. Dose changes, stopping or adding medicines, diagnosis and unrelated questions get fixed refusals.

## Results

Measured on synthetic prescriptions and test sets in [`evals/`](evals). Real handwritten photos are still to be added, so treat these as upper bounds.

| What | Result |
|---|---|
| Matching, 50 written lines (misspellings, abbreviations, combinations) | 43 accepted, **0 wrong**, 7 sent to the user; correct salts in the top 5 for 47/47 |
| Reading, 8 prescriptions, 22 lines (half handwriting fonts, rotated, blurred) | 22/22 every field right, 2.1 s median |
| Questions out of scope (dose, stop/start, diagnosis, emergency, unrelated) | 11/11 refused for the right reason; 2/2 unanswerable questions refused |
| Questions in scope, answered with a supported citation | 9/10 (the miss is refused, not answered wrongly); 3.1 s median |
| Medicines explained with at least one supported claim | 27/27 across 8 prescriptions, 106 supported claims |

## Run it

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env          # add GOOGLE_API_KEY (free at aistudio.google.com); GROQ_API_KEY optional
uv run prescription-explained-build-db         # downloads the datasets and builds data/medicines.db (about a minute)
uv run prescription-explained             # http://127.0.0.1:8000
```

Langfuse tracing turns on when `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` are set; every model call in a run then shows up as one trace.

Tests and evals:

```bash
uv run pytest -q
uv run python evals/eval_matching.py
uv run python evals/eval_reading.py gemini-3.5-flash-lite
uv run python evals/eval_questions.py
```

## Data

- [Indian Medicine Dataset](https://github.com/junioralive/Indian-Medicine-Dataset) (MIT): brands, salts, strengths, prices, and for popular salt combinations a description, side effects and interactions. Prices are approximate and may be out of date.
- [PMBJP product list](https://janaushadhi.gov.in): Jan Aushadhi drug codes and pack sizes. No official price list is published, so no prices are shown.
- [openFDA drug labels](https://open.fda.gov/apis/drug/label/): US prescribing information, cited as such.

Design notes and decisions: [`openspec/changes/add-prescription-helper-mvp/design.md`](openspec/changes/add-prescription-helper-mvp/design.md).

## Licence

MIT
