from langchain_core.runnables import RunnableLambda

from prescription_explained.explain import Writer, rx_source
from prescription_explained.models import (
    Claim,
    Explanation,
    FieldConfidence,
    Line,
    MedicineRecord,
    Product,
    Salt,
    Source,
)
from prescription_explained.retrieval import chunks, top_passages
from prescription_explained.safety import QuestionScope, Verdicts

SURE = FieldConfidence(name=1, dose=1, timing=1, duration=1)
LINE = Line(
    record=MedicineRecord(
        name_as_written="Tab Dolo 650", morning=1, night=1, food="after", duration_days=5,
        confidence=SURE,
    ),
    chosen=Product(
        id="1", name="Dolo 650 Tablet", salts=[Salt(name="paracetamol", strength="650mg")]
    ),
)  # fmt: skip
ENTRY = Source(id="entry:paracetamol", kind="medicine-entry", title="Entry", text="Used for fever.")


def writer(explanation, verdicts, scope="about_prescription"):
    return Writer(
        RunnableLambda(lambda m: Explanation(claims=explanation)),
        RunnableLambda(lambda m: Verdicts(supported=verdicts)),
        RunnableLambda(lambda m: QuestionScope(scope=scope)),
    )


def test_prescription_source_describes_the_doctors_instructions():
    src = rx_source(0, LINE)
    assert src.id == "rx:0"
    assert src.text == (
        "The doctor wrote: Tab Dolo 650, to be taken once in the morning and once at night "
        "(nothing in the afternoon), amount per dose not written, after food, for 5 days."
    )


def test_timing_for_sos_and_three_times_a_day():
    from prescription_explained.explain import timing_phrase

    sos = MedicineRecord(name_as_written="x", as_needed=True, confidence=SURE)
    tds = MedicineRecord(name_as_written="x", morning=1, afternoon=1, night=1, confidence=SURE)
    assert timing_phrase(sos) == "only when needed (SOS), not at fixed times"
    assert timing_phrase(tds) == "once in the morning and once in the afternoon and once at night"


def test_explanation_keeps_only_supported_cited_claims():
    claims = [
        Claim(text="Used for fever.", source_id="entry:paracetamol"),
        Claim(text="Take it after food, twice a day.", source_id="rx:0"),
        Claim(text="It cures infections.", source_id="entry:paracetamol"),
        Claim(text="Invented.", source_id="nowhere"),
    ]
    kept = writer(claims, [True, True, False]).explain(LINE, [ENTRY, rx_source(0, LINE)], "en")
    assert [c.text for c in kept] == ["Used for fever.", "Take it after food, twice a day."]


def test_out_of_scope_question_is_refused_without_answering():
    w = writer([], [], scope="diagnosis")
    claims, refusal = w.answer("Do I have typhoid?", [LINE], [ENTRY], "en", retrieve=lambda q, s: s)
    assert claims == []
    assert "can't diagnose" in refusal


def test_unanswerable_question_gets_the_fixed_refusal_in_hindi():
    w = writer([Claim(text="गलत", source_id="entry:paracetamol")], [False])
    claims, refusal = w.answer("Can I drive?", [LINE], [ENTRY], "hi", retrieve=lambda q, s: s)
    assert claims == []
    assert refusal.startswith("यह जानकारी")


def test_chunks_keep_the_source_id():
    long = Source(id="x", kind="fda-label", title="t", text="A sentence here. " * 100)
    parts = chunks(long)
    assert len(parts) > 1 and all(p.id == "x" for p in parts)


def test_top_passages_ranks_by_similarity():
    a = Source(id="a", kind="fda-label", title="a", text="about food")
    b = Source(id="b", kind="fda-label", title="b", text="about driving")

    def embed(texts):
        return [[1.0, 0.0] if "food" in t else [0.0, 1.0] for t in texts]

    assert [p.id for p in top_passages("food?", [b, a], k=1, embed=embed)] == ["a"]


def test_passages_from_one_source_are_merged():
    long = Source(
        id="x", kind="fda-label", title="t", text="Alcohol warning. " * 60 + "Food. " * 200
    )

    def embed(texts):
        return [[1.0, 0.0]] * len(texts)

    [merged] = top_passages("alcohol?", [long], k=6, embed=embed)
    assert merged.id == "x" and "Alcohol warning." in merged.text and "Food." in merged.text


def test_retrieval_uses_the_english_translation():
    seen = []
    w = Writer(
        RunnableLambda(lambda m: Explanation(claims=[])),
        RunnableLambda(lambda m: Verdicts(supported=[])),
        RunnableLambda(lambda m: QuestionScope(scope="about_prescription", english="Alcohol?")),
    )
    w.answer("शराब?", [LINE], [ENTRY], "hi", retrieve=lambda q, s: seen.append(q) or s)
    assert seen == ["Alcohol?"]


def test_follow_up_is_rewritten_with_the_medicine_and_history():
    seen = {}

    def scope(messages):
        seen["context"] = messages[1].content
        return QuestionScope(scope="about_prescription", english="Can I take Dolo 650 with milk?")

    w = Writer(
        RunnableLambda(lambda m: seen.update(asked=m[1].content) or Explanation(claims=[])),
        RunnableLambda(lambda m: Verdicts(supported=[])),
        RunnableLambda(scope),
    )
    history = [("user", "What is it for?"), ("assistant", "Used for fever.")]
    w.answer(
        "And with milk?", [LINE], [ENTRY], "en",
        retrieve=lambda q, s: seen.update(query=q) or s, history=history, focus="Dolo 650 Tablet",
    )  # fmt: skip
    assert seen["context"].splitlines() == [
        "Medicine being discussed: Dolo 650 Tablet",
        "Patient: What is it for?",
        "Assistant: Used for fever.",
        "Latest question: And with milk?",
    ]
    assert seen["query"] == "Can I take Dolo 650 with milk?"
    assert "The question in full: Can I take Dolo 650 with milk?" in seen["asked"]


def test_rules_still_refuse_a_dose_follow_up_before_any_model():
    w = Writer(None, None, None)  # any model call would fail
    claims, refusal = w.answer(
        "Can I take a double dose?", [LINE], [ENTRY], "en",
        history=[("user", "What is it for?")], focus="Dolo 650 Tablet",
    )  # fmt: skip
    assert claims == [] and "can't change doses" in refusal


def test_answers_always_see_which_brand_contains_which_ingredient():
    seen = {}
    product = Source(
        id="product:1",
        kind="product",
        title="Composition",
        text="Dolo 650 Tablet contains Paracetamol.",
    )
    w = Writer(
        RunnableLambda(lambda m: seen.update(prompt=m[0].content) or Explanation(claims=[])),
        RunnableLambda(lambda m: Verdicts(supported=[])),
        RunnableLambda(
            lambda m: QuestionScope(scope="about_prescription", english="Which is for fever?")
        ),
    )
    w.answer("Which is for fever?", [LINE], [ENTRY, product], "en", retrieve=lambda q, s: [ENTRY])
    assert "[product:1]" in seen["prompt"] and "[entry:paracetamol]" in seen["prompt"]


def test_an_answer_that_only_names_ingredients_is_refused():
    product = Source(
        id="product:1", kind="product", title="C", text="Dolo 650 Tablet contains Paracetamol."
    )
    w = writer([Claim(text="Dolo 650 Tablet contains Paracetamol.", source_id="product:1")], [True])
    claims, refusal = w.answer(
        "Can I take it with Razo?", [LINE], [product], "en", retrieve=lambda q, s: s
    )
    assert claims == [] and refusal.startswith("I couldn't find")
