import sqlite3
from pathlib import Path

import pytest

from prescription_explained.data.build import SCHEMA, load_products

FIXTURE = Path(__file__).parent / "fixtures" / "medicines.csv"


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript(SCHEMA)
    load_products(c, FIXTURE)
    return c


def test_brands_with_the_same_salt_share_a_key(conn):
    rows = conn.execute("select name from products where salts_key='paracetamol:650mg'").fetchall()
    assert {r[0] for r in rows} == {"Dolo 650 Tablet", "Pacimol 650 Tablet"}


def test_units_form_and_discontinued(conn):
    units, form, disc = conn.execute(
        "select units, form, discontinued from products where id='1'"
    ).fetchone()
    assert (units, form, disc) == (15, "tablet", 0)
    assert conn.execute("select units, discontinued from products where id='4'").fetchone() == (
        None,
        1,
    )


def test_two_salt_rows_from_short_columns_may_be_incomplete(conn):
    assert conn.execute("select composition_complete from products where id='3'").fetchone() == (0,)
    assert conn.execute("select composition_complete from products where id='1'").fetchone() == (1,)


def test_label_facts_are_shared_by_salt(conn):
    row = conn.execute("select source_product_name from salt_info where names_key='paracetamol'")
    assert row.fetchone() == ("Dolo 650 Tablet",)
