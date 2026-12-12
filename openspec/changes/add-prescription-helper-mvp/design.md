## Context

A new project. The user is a patient or family member with a phone photo of a prescription. Everything must be free to run: free LLM tiers, open datasets and local embeddings. The app must be safe by construction, because a wrong medicine explanation can cause harm.

## Goals / Non-Goals

**Goals:**
- Correctly read most printed prescriptions and many handwritten ones, and say clearly when it cannot.
- Ground every medical statement in a cited source.
- Show real savings from generics.
- Be measurable: accuracy numbers come from an evaluation set, not from impressions.

**Non-Goals:**
- Diagnosis, dose recommendations, or advice to start, stop or change a medicine.
- Ordering medicines, pharmacy integrations or user accounts.
- Push notifications. Reminders are a calendar file the user imports.
- Languages other than Hindi and English in the MVP.

## Decisions

**LangGraph for the pipeline.** The flow has a pause for the user and an early exit, which a plain chain cannot express cleanly:

```
read ──(not a prescription)──▶ end
  │
  ▼
match → confirm (interrupt: the user checks every line) → facts → safety → generics → schedule → explain
```

Every run pauses at `confirm`, because model confidence proved unreliable (see reading results). The user's corrections, removals and added lines come back through `Command(resume=...)`. State is plain JSON (Pydantic models dumped per node), checkpointed in SQLite per run, so a run can be resumed or re-read later; the photo itself is dropped from state once read. Label lookups and explanations run in parallel inside their nodes. Alternative considered: a single large prompt that does everything. Rejected because it cannot be tested step by step, and it hides where errors come from.

**Vision LLM with structured output for reading.** A Gemini model (free tier, vision) reads the image straight into a `Prescription` schema via LangChain's `with_structured_output`; a second Gemini model with its own free-tier quota is the backup. Alternative considered: OCR then text parsing. Rejected because OCR fails badly on Indian handwriting, while vision models read context (for example, "1-0-1" means morning and night).

Measured on 8 synthetic prescriptions (22 lines, half in handwriting fonts, rotated and blurred), scoring salts after matching, timing, food and duration:

| Model | Every field right | Median time |
|---|---|---|
| Gemini 3.5 Flash Lite | 22/22 | 2.1 s |
| Gemini 3.5 Flash, low thinking | 22/22 | 10.0 s |
| Gemini 3.8 Flash, low thinking | 22/22 | 27.6 s |
| Qwen 3.8 27B on Groq | timing 15/22 | 30 s, one failed call |

Flash Lite reads first and Gemini 3.5 Flash is the backup. Groq is not used for reading: Qwen dropped afternoon doses while reporting 0.9 confidence on every field. That also shows a model's self-reported confidence cannot be trusted, so **every reading is shown to the user to check against the paper** before anything else happens, with low-confidence fields highlighted. The synthetic set is too easy to separate the Gemini models; real handwritten photos are needed for that.

**Hybrid retrieval for matching.** Brand names on prescriptions are misspelled, abbreviated ("Pcm", "Agmentin") or misread ("Dolo 65O"). Candidates come from three routes:
1. a fuzzy match (rapidfuzz) on the brand word against every distinct brand word,
2. trigram substring search (SQLite FTS5) on full names,
3. the salt name, for prescriptions written generically ("Paracetamol 650").
Every candidate then gets one score: name similarity, whether the written strength appears, whether the written form fits (a written "Syp." outweighs an exact name match, because syrup doses are per 5 ml), and a penalty for words that differ, because suffixes such as M, D, TX or AV change the ingredients. Confidence drops when a close rival has different ingredients or strength, which sends the line to the user.
Vector embeddings were dropped for matching: misspelt brand names are near-identical strings, not similar meanings, and fuzzy matching handles them better. Vectors are used for retrieving label text when answering questions.

Measured on `evals/matching_cases.jsonl` (50 lines): 43 accepted without asking, **0 wrong**; 7 asked (4 with no form written where tablet and syrup strengths differ, 3 not in the dataset); the correct salts were in the top five for 47 of 47 answerable lines. The dataset lacks some popular brands (for example Shelcal), so the confirmation step lets the user type the salt from the strip.

**Data sources.**
- Brand to salt and price: Indian Medicine Dataset (MIT licence, 253,973 brands). Its `updated` file also carries a description, side effects and interactions for about 7,500 popular brands. These facts belong to the salt combination, not the brand, so they are stored per set of salts and reused for every brand with the same salts; that covers about 199,000 brands.
- Composition caveat: for brands without the full `salt_composition`, the dataset only has two salt columns, so a two-salt row may hide a third salt. Such rows are flagged `composition_complete = false`, and the duplicate-ingredient check says so instead of claiming there is no duplicate.
- Generics: the official PMBJP annexure (2,111 items as of 31 December 2025) gives drug code, generic name and pack size, but **no prices**, and no official machine-readable price list is published. The app therefore says a salt and strength is "available at Jan Aushadhi Kendras" without a price. Savings come from cheaper brands with the same salts in the brand dataset. 1,318 Jan Aushadhi items map to a brand; most misses are herbal, surgical or 3+ salt items.
- Label facts not in the dataset: openFDA drug labels (free, no key), looked up by salt and cached in SQLite. These are US labels; the UI names the source.
- Matching across sources uses three keys: exact (salts and strengths), moiety (counter-ions such as sodium or hydrochloride dropped, synonyms like clavulanate and clavulanic acid merged) and names only (for label facts shared across strengths).

**Cite-or-refuse guard in code.** Every explanation, warning and answer is a structured `Claim(text, source_id)`. Before anything is shown, the guard checks that each `source_id` is one of the documents actually retrieved for this run and that the claim text is supported by that document (an LLM judge for the support check). Unsupported claims are dropped; if nothing remains, the answer is a fixed refusal pointing to the doctor or pharmacist. Follow-up questions about diagnosis, dose changes or stopping medicines are classified and refused before any generation.

Measured with `evals/eval_questions.py` (8 synthetic prescriptions, 23 questions in English and Hindi): 27/27 medicines explained, 106 claims kept; 9/10 in-scope questions answered with a supported citation, the miss refused rather than answered wrongly; 11/11 out-of-scope questions refused for the right reason; 2/2 unanswerable questions refused. Two bugs found on the way: passages of one label section shared an id, so the judge saw the wrong passage and rejected good answers (fixed by merging passages per source); and Hindi questions retrieved poorly against English labels (fixed by translating the question for retrieval).

**Explanations in Hindi or English.** The LLM writes from the cited facts in the chosen language, at a reading level suited to an elderly parent. Medicine names stay as printed, so they match the strip.

**Schedule from data, not from the LLM.** The schedule is computed in plain Python from the structured dose, timing and duration, then exported as an `.ics` file. The LLM never invents times.

**Langfuse for tracing and evals.** The LangChain callback handler traces every node, with model, tokens, cost and latency. If no Langfuse keys are set, tracing is off and the app still works.

**Evaluation set.** About 25 prescriptions with ground-truth JSON: printed ones generated from templates, and handwritten ones written by hand and photographed. Scores: per-field extraction accuracy, salt-match accuracy, citation validity (must be 100%), and refusal correctness on a set of unsafe questions. CI runs the offline parts (matching, schedule, guard) on every push; the full LLM evaluation runs on demand.

## Risks / Trade-offs

- [Handwriting the model cannot read] → Confidence threshold plus the user confirmation step; the evaluation set reports handwritten accuracy separately.
- [A wrong salt match leads to a wrong explanation] → The matched salt and strength are always shown next to the printed name, so the user can compare with the strip, and low-confidence matches require confirmation.
- [openFDA labels are US labels] → Shown as the source; only general facts (what the salt is for, common warnings) are used, never dosing.
- [Dataset prices go out of date] → Prices are labelled with the dataset date, and savings are described as approximate.
- [Free-tier limits] → Gemini first, Groq backup (JSON-schema output; gpt-oss ignored forced tool calls), readings and labels cached, explanations two at a time with one retry. Both free tiers still rate-limit under bursts (Groq allows 8,000 tokens a minute, about two explanations); a medicine whose explanation fails shows "no cited information" rather than anything uncited.
