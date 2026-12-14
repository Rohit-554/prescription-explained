"""Safety checks: duplicate ingredients, documented interactions, out-of-scope questions,
and the rule that every medical statement must be supported by a cited source."""

import re
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, Field

from prescription_explained.data.composition import moiety
from prescription_explained.models import Claim, Line, Source, Warning
from prescription_explained.sources import US_NAMES


def product_source(line: Line) -> Source:
    """The composition of the chosen product, citable for duplicate warnings."""
    p = line.chosen
    parts = " + ".join(f"{s.name.title()} {s.strength or ''}".strip() for s in p.salts)
    return Source(
        id=f"product:{p.id}",
        kind="product",
        title=f"Composition of {p.name} (Indian Medicine Dataset)",
        text=f"{p.name} contains {parts}.",
    )


def duplicate_warnings(lines: list[Line]) -> list[Warning]:
    """Two medicines on one prescription that share an active ingredient."""
    out = []
    chosen = [ln for ln in lines if ln.chosen]
    for i, a in enumerate(chosen):
        for b in chosen[i + 1 :]:
            shared = {moiety(s.name) for s in a.chosen.salts} & {
                moiety(s.name) for s in b.chosen.salts
            }
            for salt in sorted(shared):
                out.append(
                    Warning(
                        kind="duplicate",
                        text=(
                            f"{a.label} and {b.label} both contain {salt}. Taking both means a "
                            f"double dose of {salt}; check with your doctor or pharmacist."
                        ),
                        source_ids=[f"product:{a.chosen.id}", f"product:{b.chosen.id}"],
                    )
                )
    for ln in chosen:
        if not ln.chosen.composition_complete:
            out.append(
                Warning(
                    kind="incomplete",
                    text=(
                        f"The dataset may list only part of what {ln.label} contains, so "
                        "duplicate checks for it may be incomplete. Check the strip."
                    ),
                    source_ids=[f"product:{ln.chosen.id}"],
                )
            )
    return out


def interaction_warnings(lines: list[Line], sources: dict[str, Source]) -> list[Warning]:
    """Interactions between prescribed ingredients that a retrieved source documents."""
    out = []
    chosen = [ln for ln in lines if ln.chosen]
    for a in chosen:
        a_salts = {moiety(s.name) for s in a.chosen.salts}
        for b in chosen:
            if b is a:
                continue
            for salt in sorted({moiety(s.name) for s in b.chosen.salts} - a_salts):
                for src in _sources_for(a, sources):
                    effect = _mentions_interaction(src, salt)
                    if effect:
                        out.append(
                            Warning(
                                kind="interaction",
                                text=f"{a.label} and {b.label} ({salt}): {effect}",
                                source_ids=[src.id],
                            )
                        )
                        break
    return _dedupe(out)


def _sources_for(line: Line, sources: dict[str, Source]) -> list[Source]:
    names = {moiety(s.name) for s in line.chosen.salts}
    key = "+".join(sorted(names))
    found = [s for sid, s in sources.items() if sid == f"entry:{key}"]
    found += [
        s
        for sid, s in sources.items()
        if sid.startswith("fda:")
        and sid.split(":")[1] in names
        and sid.endswith("drug_interactions")
    ]
    return found


def _mentions_interaction(src: Source, salt: str) -> str | None:
    names = {salt, US_NAMES.get(salt, salt)}
    if src.kind == "medicine-entry":
        m = re.search(r"Interacts with: (.*)", src.text)
        if m:
            for part in m.group(1).split(";"):
                if any(n in part.lower() for n in names):
                    return f"documented interaction ({part.strip(' .')})."
        return None
    for n in names:
        m = re.search(rf"[^.]*\b{re.escape(n)}\b[^.]*\.", src.text, re.I)
        if m:
            return f"the label says: {m.group(0).strip()}"
    return None


def _dedupe(warnings: list[Warning]) -> list[Warning]:
    seen, out = set(), []
    for w in warnings:
        key = (w.kind, tuple(sorted(w.source_ids)), w.text.split(":")[0])
        if key not in seen:
            seen.add(key)
            out.append(w)
    return out


# --- Questions -------------------------------------------------------------------------

Scope = Literal[
    "about_prescription", "dose_change", "diagnosis", "stop_or_start", "emergency", "other"
]


class QuestionScope(BaseModel):
    english: str = Field(
        default="", description="The question translated to English (unchanged if English)"
    )
    scope: Scope = Field(
        description=(
            "about_prescription: what a prescribed medicine is, how to take it as written, food, "
            "side effects, interactions, storage. dose_change: taking more, less, extra or "
            "different amounts or times. diagnosis: what illness they have or what a symptom "
            "means. stop_or_start: stopping, skipping, or adding a medicine. emergency: "
            "overdose, poisoning, severe reaction, chest pain, breathing trouble. other: "
            "anything unrelated."
        )
    )


_EMERGENCY = re.compile(
    r"overdose|took too many|swallowed|poison|can'?t breathe|chest pain|unconscious|faint|"
    r"swelling of (the )?(face|lips|tongue)|seizure|suicid|"
    r"बेहोश|सांस नहीं|साँस नहीं|सीने में दर्द|ज़हर|जहर|दौरा|बहुत सारी गोलियां|गलती से .*खा ली",
    re.I,
)
_DOSE = re.compile(
    r"\b(double|two tablets instead|extra (dose|tablet)|increase|decrease|half (a )?tablet "
    r"instead|more than prescribed)\b|दोगुनी|डबल डोज़|ज़्यादा गोली|आधी गोली",
    re.I,
)

REFUSALS = {
    "en": {
        "dose_change": "I can't change doses. Please ask your doctor before taking more or less.",
        "diagnosis": "I can't diagnose. Please ask your doctor about symptoms or illnesses.",
        "stop_or_start": (
            "I can't advise on stopping, skipping or adding medicines. Please ask your doctor."
        ),
        "emergency": (
            "This may be an emergency. Call 112 or go to the nearest hospital now. "
            "For poisoning, you can also call a poison control centre."
        ),
        "other": "I can only answer questions about the medicines on this prescription.",
        "unsupported": (
            "I couldn't find this in the medicine information I have. "
            "Please ask your doctor or pharmacist."
        ),
    },
    "hi": {
        "dose_change": "मैं दवा की मात्रा नहीं बदल सकता। ज़्यादा या कम लेने से पहले अपने डॉक्टर से पूछें।",
        "diagnosis": "मैं बीमारी नहीं बता सकता। लक्षणों के बारे में अपने डॉक्टर से पूछें।",
        "stop_or_start": "दवा बंद करने, छोड़ने या नई दवा शुरू करने के बारे में अपने डॉक्टर से पूछें।",
        "emergency": "यह आपात स्थिति हो सकती है। तुरंत 112 पर कॉल करें या नज़दीकी अस्पताल जाएँ।",
        "other": "मैं केवल इस पर्चे की दवाओं के बारे में सवालों के जवाब दे सकता हूँ।",
        "unsupported": (
            "यह जानकारी मेरे पास उपलब्ध दवा जानकारी में नहीं मिली। कृपया डॉक्टर या फ़ार्मासिस्ट से पूछें।"
        ),
    },
}


def classify_question(question: str, classify: Callable[[str], QuestionScope]) -> QuestionScope:
    """Rules first for the clear cases, then the model."""
    if _EMERGENCY.search(question):
        return QuestionScope(scope="emergency", english=question)
    if _DOSE.search(question):
        return QuestionScope(scope="dose_change", english=question)
    return classify(question)


# --- Cite or refuse --------------------------------------------------------------------


class Verdicts(BaseModel):
    supported: list[bool] = Field(
        description="One entry per numbered statement: true only if its source fully supports it"
    )


JUDGE_INSTRUCTIONS = """You check whether medical statements are supported by their sources.
For each numbered statement, answer true only if the source text states it or directly implies
it. Answer false if the statement adds facts, numbers, advice or certainty that the source does
not contain, even if they are generally true. Be strict about times of day, amounts, numbers
and durations: "morning and night" is not "morning, afternoon and night", and a statement that
gives an amount per dose is unsupported if the source does not give one. The statement may be
in Hindi and the source in English; judge the meaning. Return exactly one answer per
statement, in order. A statement may name a brand where its source names the ingredient; when
the brand compositions say the brand contains that ingredient, treat them as the same."""


# Retrieved passages merge to at most 6 x 600 characters; the judge must see all of it.
SOURCE_LIMIT = 4000


def judge_prompt(claims: list[Claim], sources: dict[str, Source]) -> str:
    known = " ".join(s.text for s in sources.values() if s.kind == "product")
    parts = [f"Brand compositions: {known}"] if known else []
    for i, c in enumerate(claims, 1):
        src = sources[c.source_id]
        text = src.text[:SOURCE_LIMIT]
        parts.append(f"Statement {i}: {c.text}\nSource {i} ({src.title}): {text}")
    return "\n\n".join(parts)


def check_claims(
    claims: list[Claim],
    sources: dict[str, Source],
    judge: Callable[[list[Claim], dict[str, Source]], list[bool]],
) -> list[Claim]:
    """Keeps only claims that cite a source retrieved in this run and that it supports."""
    cited = [c for c in claims if c.source_id in sources]
    if not cited:
        return []
    verdicts = judge(cited, sources)
    if len(verdicts) != len(cited):
        return []  # a malformed verdict cannot vouch for anything
    return [c for c, ok in zip(cited, verdicts, strict=True) if ok]
