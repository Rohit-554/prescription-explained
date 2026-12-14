"""Writes explanations and answers from cited sources, then keeps only supported claims."""

from collections.abc import Callable, Sequence

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable

from prescription_explained.models import Claim, Explanation, Line, Source
from prescription_explained.retrieval import top_passages
from prescription_explained.safety import (
    JUDGE_INSTRUCTIONS,
    REFUSALS,
    QuestionScope,
    Verdicts,
    check_claims,
    classify_question,
    judge_prompt,
)
from prescription_explained.safety import SOURCE_LIMIT as JUDGE_LIMIT

LANGUAGES = {"en": "simple English", "hi": "simple everyday Hindi in Devanagari script"}

EXPLAIN = """You explain a doctor's prescription to a patient or a family member, who may be
elderly and not medically trained. Write in {language}. Keep medicine names exactly as given.

Write 3 to 6 short sentences about this medicine:
- what it is usually used for,
- how the doctor asked for it to be taken (from the prescription source),
- the most important warnings or common side effects.

Rules:
- Use only facts stated in the sources below. Each sentence must give the id of the one source
  it comes from. Never cite a source for something it does not say.
- Never suggest a dose, a change of dose, stopping, or another medicine.
- Do not say why this patient was prescribed it; you do not know their illness.
- Prefer the Indian medicine entry for what it is used for; US labels may describe uses
  approved in the US only.

Sources:
{sources}"""

ANSWER = """You answer a question about the medicines on a patient's prescription. Write in
{language}, in 1 to 4 short sentences.

Use only facts stated in the passages below, and give for each sentence the id of the passage
it comes from. Every sentence must help answer the question; do not restate what is on the
prescription. Passages about an ingredient apply to the brands that contain it, as the
"Composition" passages show. If the passages do not answer the question, return no sentences.
Never suggest a dose, a change of dose, stopping, or another medicine.

Prescribed medicines: {medicines}

Passages:
{sources}"""


SCOPE = "Classify the patient's question and translate it to English."

CONDENSE = """ The latest question may be a follow-up in a conversation about a medicine. In
`english`, rewrite it as a standalone question that names what it refers to, for example the
medicine. Classify the standalone question."""

HISTORY_TURNS = 6

# Short sources sent with every answer: each medicine's composition and the doctor's instruction.
ANCHOR_KINDS = ("product", "prescription")


def scope_context(question: str, history: Sequence[tuple[str, str]], focus: str | None) -> str:
    """The latest question with the medicine and recent turns it may refer to."""
    if not history and not focus:
        return question
    parts = [f"Medicine being discussed: {focus}"] if focus else []
    for role, text in history[-HISTORY_TURNS:]:
        parts.append(f"{'Patient' if role == 'user' else 'Assistant'}: {text[:400]}")
    parts.append(f"Latest question: {question}")
    return "\n".join(parts)


def format_sources(sources: list[Source], limit: int = 2500) -> str:
    return "\n\n".join(f"[{s.id}] {s.title}\n{s.text[:limit]}" for s in sources)


def timing_phrase(r) -> str:
    """'1-0-1' spelled out, so no model has to decode the pattern."""
    if r.as_needed:
        return "only when needed (SOS), not at fixed times"
    words = {1: "once", 2: "twice", 3: "three times"}
    parts = [
        f"{words.get(n, f'{n} times')} {when}"
        for n, when in ((r.morning, "in the morning"), (r.afternoon, "in the afternoon"),
                        (r.night, "at night"))
        if n
    ]  # fmt: skip
    if not parts:
        return "at times not written on the prescription"
    nothing = [
        w
        for n, w in ((r.morning, "morning"), (r.afternoon, "afternoon"), (r.night, "night"))
        if not n
    ]
    text = " and ".join(parts)
    return text + (f" (nothing in the {' or '.join(nothing)})" if nothing else "")


def rx_source(index: int, line: Line) -> Source:
    """What the doctor wrote for this line, citable for 'how to take it'."""
    r = line.record
    parts = [f"The doctor wrote: {r.name_as_written}", f"to be taken {timing_phrase(r)}"]
    parts.append(f"{r.dose} each time" if r.dose else "amount per dose not written")
    if r.food:
        parts.append({"with": "with food"}.get(r.food, f"{r.food} food"))
    parts.append(f"for {r.duration_days} days" if r.duration_days else "duration not written")
    if r.notes:
        parts.append(r.notes)
    return Source(
        id=f"rx:{index}",
        kind="prescription",
        title="Your prescription",
        text=", ".join(parts) + ".",
    )


class Writer:
    """Explanations and answers, each passed through the cite-or-refuse guard."""

    def __init__(self, explain_model: Runnable, judge_model: Runnable, scope_model: Runnable,
                 config: dict | None = None):  # fmt: skip
        self.explain_model = explain_model
        self.judge_model = judge_model
        self.scope_model = scope_model
        self.config = config or {}

    def judge(self, claims: list[Claim], sources: dict[str, Source]) -> list[bool]:
        verdict: Verdicts = self.judge_model.invoke(
            [SystemMessage(JUDGE_INSTRUCTIONS), HumanMessage(judge_prompt(claims, sources))],
            config=self.config,
        )
        return verdict.supported

    def explain(self, line: Line, sources: list[Source], language: str) -> list[Claim]:
        by_id = {s.id: s for s in sources}
        prompt = EXPLAIN.format(language=LANGUAGES[language], sources=format_sources(sources))
        out: Explanation = self.explain_model.invoke(
            [SystemMessage(prompt), HumanMessage(f"Explain {line.label}.")], config=self.config
        )
        return check_claims(out.claims, by_id, self.judge)

    def answer(
        self,
        question: str,
        lines: list[Line],
        sources: list[Source],
        language: str,
        retrieve: Callable = top_passages,
        history: Sequence[tuple[str, str]] = (),
        focus: str | None = None,
    ) -> tuple[list[Claim], str | None]:
        """Returns supported claims, or a fixed refusal when there are none.

        `history` is the chat so far as (role, text) pairs, and `focus` the medicine being
        discussed; with either, follow-ups are rewritten into standalone questions.
        """
        context = scope_context(question, history, focus)
        scoped = classify_question(
            question,
            lambda q: self.scope_model.invoke(
                [SystemMessage(SCOPE if context == question else SCOPE + CONDENSE),
                 HumanMessage(context)],
                config=self.config,
            ),
        )  # fmt: skip
        refusals = REFUSALS[language]
        if scoped.scope != "about_prescription":
            return [], refusals[scoped.scope]
        # English labels are found more reliably with an English query.
        passages = retrieve(scoped.english or question, sources)
        # Retrieved facts name ingredients, not brands; these one-line sources link the two.
        found = {p.id for p in passages}
        passages = [s for s in sources if s.kind in ANCHOR_KINDS and s.id not in found] + passages
        by_id = {s.id: s for s in passages}
        prompt = ANSWER.format(
            language=LANGUAGES[language],
            medicines=focus or ", ".join(ln.label for ln in lines),
            sources=format_sources(passages, limit=JUDGE_LIMIT),
        )
        asked = question
        if context != question and scoped.english and scoped.english != question:
            asked = f"{question}\n\nThe question in full: {scoped.english}"
        out: Explanation = self.explain_model.invoke(
            [SystemMessage(prompt), HumanMessage(asked)], config=self.config
        )
        claims = check_claims(out.claims, by_id, self.judge)
        # Naming what each brand contains is context, not an answer.
        if all(by_id[c.source_id].kind == "product" for c in claims):
            claims = []
        return (claims, None) if claims else ([], refusals["unsupported"])


def build_writer(settings, config: dict | None = None) -> Writer:
    from prescription_explained.llm import text_model

    return Writer(
        text_model(settings, Explanation),
        text_model(settings, Verdicts),
        text_model(settings, QuestionScope),
        config,
    )
