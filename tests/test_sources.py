import sqlite3
from pathlib import Path

from prescription_explained.data.build import SCHEMA, load_products
from prescription_explained.models import Salt
from prescription_explained.sources import LabelClient, dataset_source

FIXTURE = Path(__file__).parent / "fixtures" / "medicines.csv"

OTC = {
    "set_id": "otc-1",
    "openfda": {"generic_name": ["ACETAMINOPHEN"], "product_type": ["HUMAN OTC DRUG"]},
    "indications_and_usage": ["temporarily relieves minor aches and pains"],
}
RX = {
    "set_id": "rx-1",
    "openfda": {
        "generic_name": ["ACETAMINOPHEN"],
        "brand_name": ["Ofirmev"],
        "product_type": ["HUMAN PRESCRIPTION DRUG"],
    },
    "indications_and_usage": ["management of mild to moderate pain"],
    "warnings": ["Hepatotoxicity"],
    "dosage_and_administration": ["1000 mg every 6 hours"],
}
COMBO = {
    "set_id": "combo-1",
    "openfda": {"generic_name": ["ACETAMINOPHEN AND CODEINE"], "product_type": ["X"]},
}


def test_prescription_single_ingredient_label_is_preferred(tmp_path):
    queries = []

    def fetch(q):
        queries.append(q)
        return [COMBO, OTC, RX]

    client = LabelClient(tmp_path / "cache.db", fetch=fetch)
    sources = client.sources("paracetamol")
    assert queries == ['openfda.generic_name.exact:"ACETAMINOPHEN"']
    assert {s.id for s in sources} == {
        "fda:paracetamol:indications_and_usage",
        "fda:paracetamol:warnings",
    }
    assert all(s.url.endswith("setid=rx-1") for s in sources)


def test_dosage_is_never_a_source(tmp_path):
    client = LabelClient(tmp_path / "cache.db", fetch=lambda q: [RX])
    assert not any("dosage" in s.id for s in client.sources("paracetamol"))


def test_labels_are_cached_including_misses(tmp_path):
    calls = []
    client = LabelClient(tmp_path / "cache.db", fetch=lambda q: calls.append(q) or [])
    assert client.sources("unknownium") == []
    first = len(calls)
    assert client.sources("unknownium") == []
    assert len(calls) == first  # the miss was cached


def test_network_failure_returns_no_sources(tmp_path):
    def fetch(q):
        raise TimeoutError

    assert LabelClient(tmp_path / "cache.db", fetch=fetch).sources("paracetamol") == []


def test_dataset_entry_is_shared_by_salt():
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    load_products(conn, FIXTURE)
    src = dataset_source(conn, [Salt(name="paracetamol", strength="500mg")])
    assert src.id == "entry:paracetamol"
    assert "relieve pain" in src.text
    assert "Nimesulide (life-threatening)" in src.text
    assert dataset_source(conn, [Salt(name="unknownium")]) is None


def test_falls_back_to_labels_that_add_the_salt_form(tmp_path):
    levo = {
        "set_id": "levo-1",
        "openfda": {"generic_name": ["LEVOTHYROXINE SODIUM"], "product_type": ["X"]},
        "indications_and_usage": ["hypothyroidism"],
    }
    other = {"openfda": {"generic_name": ["LIOTHYRONINE"]}, "indications_and_usage": ["x"]}
    client = LabelClient(
        tmp_path / "cache.db", fetch=lambda q: [] if ".exact" in q else [other, levo]
    )
    assert [s.url for s in client.sources("thyroxine")] == [
        "https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid=levo-1"
    ]


def test_dataset_entry_does_not_name_another_brand():
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    load_products(conn, FIXTURE)
    src = dataset_source(conn, [Salt(name="paracetamol", strength="650mg")])
    assert "Dolo" not in src.text
    assert src.text.startswith("This medicine is a medicine used to relieve pain")


def test_parallel_lookups_share_the_cache_safely(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    client = LabelClient(tmp_path / "cache.db", fetch=lambda q: [RX])
    salts = [f"salt{i}" for i in range(20)]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(client.sources, salts))
    assert all(len(r) == 2 for r in results)
