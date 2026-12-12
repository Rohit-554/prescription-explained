## Why

Most people in India leave the clinic with a handwritten prescription they cannot read, for medicines they do not understand, at branded prices that are often three to ten times the cost of the same salt as a Jan Aushadhi generic. Pharmacists rarely have time to explain, and family members (often elderly parents) mix up doses or take the same ingredient twice from two prescriptions.

## What Changes

- Read a photo of a prescription (handwritten or printed) into structured records: medicine, strength, dose, timing and duration, each with a confidence score.
- Match every medicine to its salt composition using hybrid retrieval over about 254,000 Indian brands, and ask the user to confirm anything uncertain instead of guessing.
- Explain each medicine in plain Hindi or English, citing the label data the explanation came from.
- Build a daily dosage schedule and export it as a calendar file for reminders.
- Show cheaper options with the same salt and strength, from the Jan Aushadhi list and other brands, with the saving per course.
- Warn about duplicate ingredients and documented interactions, citing the source.
- Answer follow-up questions about the prescription only from cited label data, and refuse anything outside it (diagnosis, dose changes, whether to stop a medicine).
- Trace every run in Langfuse and score accuracy on a fixed evaluation set in CI.

## Capabilities

### New Capabilities
- `prescription-reading`: turn a prescription photo into validated structured medicine records, with a human confirmation step for low-confidence fields.
- `medicine-matching`: resolve brand names to salts and strengths through hybrid retrieval over open datasets.
- `medicine-explanation`: plain-language explanations and follow-up answers, grounded in cited label data, in Hindi or English.
- `dosage-schedule`: a daily schedule built from the structured records, with calendar export.
- `generic-alternatives`: cheaper equivalents with the same salt and strength, with prices and savings.
- `safety-checks`: duplicate ingredients, documented interactions, and the cite-or-refuse rule for every medical statement.
- `evaluation`: a labelled prescription set, scoring scripts, Langfuse tracing and CI thresholds.

### Modified Capabilities
None. This is the first change.

## Impact

- New repository with a Python package `prescription_explained`, a FastAPI app and a single-page UI.
- Dependencies: LangGraph, LangChain (Google GenAI and Groq integrations), Pydantic, FastAPI, fastembed, sqlite-vec, rapidfuzz, Langfuse, pdfplumber.
- Data build scripts download open datasets into `data/raw/` (git-ignored) and build `data/medicines.db`.
- Optional free accounts: Gemini and Groq API keys (required for reading photos), Langfuse keys (optional, for tracing).
- Not medical advice: every screen states that the app explains a doctor's prescription and does not replace the doctor or pharmacist.
