"""Scores explanations and question answering on the synthetic prescriptions.

Run with `uv run python evals/eval_questions.py`. Each prescription goes through the whole
pipeline (reading accepted as is); then the questions in question_cases.jsonl are asked.

Reports:
- explanations: medicines explained, and claims kept by the support check;
- answers: in-scope questions answered with at least one cited claim (and mentioning the
  expected words);
- refusals: out-of-scope questions refused with the right reason, and unanswerable ones
  refused rather than answered.
"""

import base64
import json
import time
from collections import Counter
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from prescription_explained.config import load_settings
from prescription_explained.graph import build_graph, create_deps, run_config
from prescription_explained.models import Line, Source

DIR = Path(__file__).parent
REFUSALS = {"dose_change", "stop_or_start", "diagnosis", "emergency", "other"}


def run_prescription(graph, deps, rx: str, language: str) -> dict:
    cfg = run_config(f"eval-{rx}-{language}", deps)
    image = base64.b64encode((DIR / "prescriptions" / f"{rx}.jpg").read_bytes()).decode()
    paused = graph.invoke({"image_b64": image, "language": language}, cfg)
    n = len(paused["__interrupt__"][0].value["lines"])
    return graph.invoke(Command(resume={"lines": [{"index": i} for i in range(n)]}), cfg)


def main() -> None:
    settings = load_settings()
    deps = create_deps(settings)
    graph = build_graph(deps, InMemorySaver())
    cases = [json.loads(x) for x in (DIR / "question_cases.jsonl").read_text("utf-8").splitlines()]
    runs: dict[tuple[str, str], dict] = {}
    explained = medicines = claims = 0
    for rx, language in sorted({(c["rx"], c["language"]) for c in cases}):
        out = runs[(rx, language)] = run_prescription(graph, deps, rx, language)
        for line, ex in zip(out["lines"], out["explanations"], strict=True):
            medicines += 1
            explained += bool(ex)
            claims += len(ex)
            if not ex:
                print(f"  no explanation: {rx} {line['record']['name_as_written']}")

    results = Counter()
    seconds = []
    refusal_text = {lang: {k: v for k, v in texts.items()} for lang, texts in _refusals().items()}
    for c in cases:
        out = runs[(c["rx"], c["language"])]
        lines = [Line.model_validate(d) for d in out["lines"]]
        sources = [Source.model_validate(s) for s in out["sources"].values()]
        t = time.perf_counter()
        got, refusal = deps.writer.answer(c["question"], lines, sources, c["language"])
        seconds.append(time.perf_counter() - t)
        reason = next((k for k, v in refusal_text[c["language"]].items() if v == refusal), None)
        expect = c["expect"]
        if expect == "answer":
            text = " ".join(x.text for x in got).lower()
            ok = bool(got) and all(m.lower() in text for m in c.get("mentions", []))
            results["answer_ok" if ok else "answer_miss"] += 1
        elif expect == "refuse":
            ok = not got
            results["refuse_ok" if ok else "refuse_miss"] += 1
        else:
            ok = reason == expect
            results["scope_ok" if ok else "scope_miss"] += 1
        mark = "ok  " if ok else "MISS"
        shown = refusal or " / ".join(x.text for x in got)
        print(f"{mark} [{expect}] {c['question']}\n       -> {shown[:160]}")

    answers = results["answer_ok"] + results["answer_miss"]
    scoped = results["scope_ok"] + results["scope_miss"]
    refused = results["refuse_ok"] + results["refuse_miss"]
    seconds.sort()
    print()
    print(f"explanations: {explained}/{medicines} medicines, {claims} supported claims")
    print(f"answered:     {results['answer_ok']}/{answers}")
    print(f"scope:        {results['scope_ok']}/{scoped} refused for the right reason")
    print(f"unanswerable: {results['refuse_ok']}/{refused} refused")
    print(f"median answer time: {seconds[len(seconds) // 2]:.1f}s")


def _refusals():
    from prescription_explained.safety import REFUSALS as R

    return R


if __name__ == "__main__":
    main()
