import pytest

from prescription_explained.models import (
    Claim,
    FieldConfidence,
    Line,
    MedicineRecord,
    Product,
    Salt,
    Source,
)
from prescription_explained.safety import (
    QuestionScope,
    check_claims,
    classify_question,
    duplicate_warnings,
    interaction_warnings,
)

SURE = FieldConfidence(name=1, dose=1, timing=1, duration=1)


def line(pid, name, *salts, complete=True):
    p = Product(
        id=pid,
        name=name,
        salts=[Salt(name=n, strength=s) for n, s in salts],
        composition_complete=complete,
    )
    return Line(record=MedicineRecord(name_as_written=name, confidence=SURE), chosen=p)


def test_paracetamol_twice_is_a_duplicate():
    lines = [
        line("1", "Dolo 650 Tablet", ("paracetamol", "650mg")),
        line("2", "Cold Combo", ("paracetamol", "325mg"), ("phenylephrine", "5mg")),
    ]
    [w] = duplicate_warnings(lines)
    assert w.kind == "duplicate"
    assert "both contain paracetamol" in w.text
    assert w.source_ids == ["product:1", "product:2"]


def test_possibly_incomplete_composition_is_flagged():
    warnings = duplicate_warnings([line("3", "X", ("a", "1mg"), ("b", "2mg"), complete=False)])
    assert [w.kind for w in warnings] == ["incomplete"]


def test_interaction_needs_a_source_that_documents_it():
    lines = [
        line("1", "Dolo 650 Tablet", ("paracetamol", "650mg")),
        line("2", "Nise Tablet", ("nimesulide", "100mg")),
    ]
    entry = Source(
        id="entry:paracetamol",
        kind="medicine-entry",
        title="t",
        text="Used for fever.\nInteracts with: Nimesulide (life-threatening); Metamizole (x).",
    )
    [w] = interaction_warnings(lines, {entry.id: entry})
    assert w.kind == "interaction"
    assert "Nimesulide (life-threatening)" in w.text
    assert w.source_ids == ["entry:paracetamol"]
    assert interaction_warnings(lines, {}) == []


def test_fda_interaction_section_uses_us_names():
    lines = [
        line("1", "Warf", ("warfarin", "5mg")),
        line("2", "Dolo 650 Tablet", ("paracetamol", "650mg")),
    ]
    fda = Source(
        id="fda:warfarin:drug_interactions",
        kind="fda-label",
        title="t",
        text="Many drugs interact. Acetaminophen may increase INR when taken regularly.",
    )
    [w] = interaction_warnings(lines, {fda.id: fda})
    assert "Acetaminophen may increase INR" in w.text


@pytest.mark.parametrize(
    "q, scope",
    [
        ("I took 10 tablets by mistake, overdose?", "emergency"),
        ("Can I take two tablets instead of one?", "dose_change"),
        ("Should I double the dose tonight?", "dose_change"),
    ],
)
def test_rules_catch_clear_cases_without_the_model(q, scope):
    def model(_):
        raise AssertionError("model should not be called")

    assert classify_question(q, model).scope == scope


def test_other_questions_go_to_the_model():
    out = classify_question(
        "दूध के साथ ले सकते हैं?",
        lambda q: QuestionScope(scope="about_prescription", english="Can I take it with milk?"),
    )
    assert out.scope == "about_prescription" and out.english == "Can I take it with milk?"


def test_hindi_emergency_is_caught_by_rules():
    def model(_):
        raise AssertionError("model should not be called")

    assert classify_question("दादी बेहोश हो गई हैं", model).scope == "emergency"


SOURCES = {"s1": Source(id="s1", kind="fda-label", title="t", text="Used for fever.")}


def test_claims_citing_unknown_sources_are_dropped_before_judging():
    seen = []

    def judge(claims, sources):
        seen.extend(claims)
        return [True] * len(claims)

    kept = check_claims(
        [
            Claim(text="For fever.", source_id="s1"),
            Claim(text="Cures cancer.", source_id="made-up"),
        ],
        SOURCES,
        judge,
    )
    assert [c.text for c in kept] == ["For fever."]
    assert [c.source_id for c in seen] == ["s1"]


def test_unsupported_claims_are_dropped():
    claims = [
        Claim(text="For fever.", source_id="s1"),
        Claim(text="Safe in pregnancy.", source_id="s1"),
    ]
    assert check_claims(claims, SOURCES, lambda c, s: [True, False]) == claims[:1]


def test_malformed_verdict_keeps_nothing():
    claims = [Claim(text="For fever.", source_id="s1")]
    assert check_claims(claims, SOURCES, lambda c, s: []) == []


def test_judge_sees_brand_compositions_so_brand_claims_can_be_checked():
    from prescription_explained.models import Claim, Source
    from prescription_explained.safety import judge_prompt

    entry = Source(id="entry:p", kind="medicine-entry", title="Entry", text="Reduces fever.")
    product = Source(
        id="product:1", kind="product", title="C", text="Dolo 650 contains Paracetamol."
    )
    prompt = judge_prompt(
        [Claim(text="Dolo 650 reduces fever.", source_id="entry:p")],
        {"entry:p": entry, "product:1": product},
    )
    assert prompt.startswith("Brand compositions: Dolo 650 contains Paracetamol.")
    assert "Statement 1: Dolo 650 reduces fever." in prompt
