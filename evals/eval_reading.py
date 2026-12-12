"""Scores prescription reading, end to end through matching, on evals/prescriptions.

Run with `uv run python evals/eval_reading.py [model ...]`. Each model is a Gemini model
name, optionally with a thinking level such as `gemini-3.5-flash@low`, or a Groq model name.
"""

import json
import sys
import time
from pathlib import Path

from langchain_core.runnables import Runnable

from dawai_dost.config import load_settings
from dawai_dost.data.composition import moiety_key
from dawai_dost.data.store import connect
from dawai_dost.matching import Matcher
from dawai_dost.models import Prescription
from dawai_dost.reader import messages_for, prepare_image

DIR = Path(__file__).with_name("prescriptions")
FIELDS = ("salts", "timing", "food", "days")


def model_for(spec: str, settings) -> Runnable:
    name, _, thinking = spec.partition("@")
    if name.startswith("gemini"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        kwargs = {"thinking_level": thinking} if thinking else {}
        llm = ChatGoogleGenerativeAI(
            model=name, google_api_key=settings.google_api_key, temperature=0, **kwargs
        )
    else:
        from langchain_groq import ChatGroq

        llm = ChatGroq(model=name, api_key=settings.groq_api_key, temperature=0)
    return llm.with_structured_output(Prescription)


def score(spec: str, settings, matcher: Matcher) -> dict:
    truth = json.loads((DIR / "truth.json").read_text(encoding="utf-8"))
    model = model_for(spec, settings)
    right = dict.fromkeys(FIELDS, 0)
    total = extra = 0
    seconds = []
    for pid, t in truth.items():
        b64, _ = prepare_image((DIR / f"{pid}.jpg").read_bytes())
        start = time.time()
        try:
            got = model.invoke(messages_for(b64))
        except Exception as e:
            print(f"  {pid}: ERROR {type(e).__name__}: {str(e)[:120]}")
            total += len(t["medicines"])
            continue
        seconds.append(time.time() - start)
        extra += max(0, len(got.medicines) - len(t["medicines"]))
        for exp, rec in zip(t["medicines"], got.medicines, strict=False):
            total += 1
            m = matcher.match(rec.name_as_written).best
            checks = {
                "salts": m is not None and moiety_key(m.product.salts) == exp["salts"],
                "timing": (rec.as_needed, rec.morning, rec.afternoon, rec.night)
                == (
                    exp.get("as_needed", False),
                    exp.get("morning", 0),
                    exp.get("afternoon", 0),
                    exp.get("night", 0),
                ),
                "food": rec.food == exp["food"],
                "days": rec.duration_days == exp["days"],
            }
            for f, ok in checks.items():
                right[f] += ok
            wrong = [f for f, ok in checks.items() if not ok]
            if wrong:
                print(f"  {pid} {rec.name_as_written!r}: wrong {wrong}")
        total += max(0, len(t["medicines"]) - len(got.medicines))
    secs = sorted(seconds)
    return {
        "model": spec,
        **{f: f"{right[f]}/{total}" for f in FIELDS},
        "extra": extra,
        "median_s": round(secs[len(secs) // 2], 1) if secs else None,
    }


def main() -> None:
    settings = load_settings()
    matcher = Matcher(connect(settings.db_path))
    specs = sys.argv[1:] or [settings.reader_model]
    rows = []
    for spec in specs:
        print(spec)
        rows.append(score(spec, settings, matcher))
    print()
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
