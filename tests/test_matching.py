import sqlite3
from pathlib import Path

import pytest

from prescription_explained.data.build import SCHEMA, load_products
from prescription_explained.matching import Matcher, Query

FIXTURE = Path(__file__).parent / "fixtures" / "matching.csv"
SURE = 0.8


@pytest.fixture(scope="module")
def matcher():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    load_products(conn, FIXTURE)
    return Matcher(conn)


def salts(result):
    return {(s.name, s.strength) for s in result.best.product.salts}


def test_query_reads_form_prefix_and_o_for_zero():
    q = Query.parse("Tab. Dolo 65O")
    assert q.form == "tablet"
    assert q.numbers == {"650"}
    assert q.brand_word == "dolo"


@pytest.mark.parametrize("written", ["Dolo 650", "Dolo 65O", "Tab. Dolo-650"])
def test_brand_with_handwriting_slips(matcher, written):
    r = matcher.match(written)
    assert r.best.product.name == "Dolo 650 Tablet"
    assert r.confidence >= SURE


def test_misspelt_brand(matcher):
    r = matcher.match("Agmentin 625 duo")
    assert salts(r) == {("amoxicillin", "500mg"), ("clavulanic acid", "125mg")}


def test_hyphenated_brand(matcher):
    assert matcher.match("Pan-D").best.product.name == "Pan-D Capsule PR"


def test_written_form_beats_exact_name(matcher):
    r = matcher.match("Syp Calpol 250")
    assert r.best.product.name.startswith("Calpol 250mg Paediatric Oral Suspension")


def test_suffix_changes_the_medicine(matcher):
    assert matcher.match("Ecosprin 75").best.product.name == "Ecosprin 75 Tablet"
    assert matcher.match("Ecosprin AV 75").best.product.name == "Ecosprin-AV 75 Capsule"
    assert matcher.match("Tab Levocet 5").best.product.name == "Levocet Tablet"


def test_generic_name(matcher):
    r = matcher.match("Paracetamol 500")
    assert r.best.route == "generic"
    assert salts(r) == {("paracetamol", "500mg")}
    assert r.confidence >= SURE


def test_unknown_name_is_not_accepted(matcher):
    assert matcher.match("Xyzzol 50").confidence < SURE
