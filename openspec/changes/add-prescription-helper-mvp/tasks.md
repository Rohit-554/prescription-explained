## 1. Project setup

- [x] 1.1 Set up the uv project, ruff, pytest, CI, `.env.example` and settings loading
- [x] 1.2 Define the Pydantic models: `MedicineRecord`, `Prescription`, `Match`, `Claim`, `Schedule`, `Alternative`

## 2. Data

- [x] 2.1 Script to download the Indian Medicine Dataset and load brands, salts, strengths and prices into SQLite
- [x] 2.2 Script to parse the Jan Aushadhi product list PDF into the same database, with salts normalized to match
- [x] 2.3 Build the trigram, brand-word and salt indexes (vectors moved to 7.3)
- [x] 2.4 openFDA label lookup by salt, cached in SQLite

## 3. Matching

- [x] 3.1 Fuzzy, trigram and salt-name candidates with one score for name, strength, form and suffixes
- [x] 3.2 Matching tests with misspellings, abbreviations and combination medicines, plus a 50-line evaluation set

## 4. Reading prescriptions

- [x] 4.1 Vision LLM to `Prescription` structured output, Gemini Flash Lite first with Gemini Flash backup
- [x] 4.2 Confirmation step: the user always checks the reading; low-confidence fields and uncertain matches are highlighted

## 5. Graph

- [x] 5.1 LangGraph with SQLite checkpointer: read, validate, match, ask user (interrupt), label facts, safety checks, generics, schedule, explain
- [x] 5.2 Langfuse callback, off when keys are missing

## 6. Safety

- [x] 6.1 Cite-or-refuse guard with a support check
- [x] 6.2 Out-of-scope question classifier and fixed refusals
- [x] 6.3 Duplicate ingredient and documented interaction checks

## 7. Outputs

- [x] 7.1 Schedule computed in Python and exported as `.ics`
- [x] 7.2 Generic alternatives with prices and savings
- [x] 7.3 Explanations and follow-up answers in Hindi or English, with fastembed vectors over label text for retrieval

## 8. App

- [x] 8.1 FastAPI endpoints: upload, confirm, results, ask, calendar download
- [x] 8.2 Single-page UI: upload, confirm fields, medicine cards, schedule, alternatives, questions, disclaimer

## 9. Evaluation and docs

- [ ] 9.1 Evaluation set: about 25 prescriptions with ground truth (8 synthetic done; real handwritten photos needed), and unsafe questions
- [x] 9.2 Evaluation scripts (matching, reading, questions) and results tables; offline checks in CI
- [ ] 9.3 README with screenshots, measured accuracy, a Langfuse trace and the safety design
