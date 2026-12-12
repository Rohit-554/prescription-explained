"""Scores the matcher on evals/matching_cases.jsonl against the built database.

Run with `uv run python evals/eval_matching.py`.
"""

import json
import sys
from pathlib import Path

from prescription_explained.config import load_settings
from prescription_explained.data.composition import moiety_key
from prescription_explained.data.store import connect
from prescription_explained.matching import Matcher

CASES = Path(__file__).with_name("matching_cases.jsonl")


def main() -> int:
    settings = load_settings()
    matcher = Matcher(connect(settings.db_path))
    threshold = settings.confidence_threshold
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line]
    accepted_right = accepted_wrong = asked = in_top5 = answerable = 0
    for case in cases:
        result = matcher.match(case["written"])
        keys = [moiety_key(c.product.salts) for c in result.candidates]
        expected = case["expected"]
        accepted = result.confidence >= threshold
        got = keys[0] if keys else None
        if expected:
            answerable += 1
            in_top5 += expected in keys
        if not accepted:
            asked += 1
            verdict = "ask"
        elif got == expected:
            accepted_right += 1
            verdict = "ok"
        else:
            accepted_wrong += 1
            verdict = "WRONG"
        name = result.best.product.name if result.best else "-"
        print(f"{verdict:5} {case['written']:22} -> {name:36} conf={result.confidence:.2f}")
    total = len(cases)
    print()
    print(f"Accepted without asking: {accepted_right + accepted_wrong}/{total}")
    print(f"  wrong when accepted:   {accepted_wrong}")
    print(f"Asked the user:          {asked}/{total}")
    print(f"Correct salts in top 5:  {in_top5}/{answerable} answerable cases")
    return 1 if accepted_wrong else 0


if __name__ == "__main__":
    sys.exit(main())
