import sqlite3
from pathlib import Path

import pytest

from prescription_explained.alternatives import cheaper_options, jan_aushadhi, units_per_course
from prescription_explained.data.build import SCHEMA, load_products
from prescription_explained.data.store import PRODUCT_COLUMNS, product_from_row
from prescription_explained.models import FieldConfidence, MedicineRecord

FIXTURE = Path(__file__).parent / "fixtures" / "medicines.csv"
SURE = FieldConfidence(name=1, dose=1, timing=1, duration=1)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    load_products(c, FIXTURE)
    c.execute(
        "INSERT INTO jan_aushadhi VALUES (?,?,?,?,?,?)",
        ("2", "Paracetamol Tablets IP 650 mg", "10's", "tablet", "[]", "paracetamol:650mg"),
    )
    return c


def product(conn, pid):
    row = conn.execute(f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = ?", (pid,)).fetchone()
    return product_from_row(row)


@pytest.mark.parametrize(
    "kw, units",
    [
        ({"morning": 1, "night": 1, "duration_days": 5}, 10),
        ({"morning": 1, "night": 1, "duration_days": 5, "dose": "1/2 tablet"}, 5),
        ({"morning": 1, "duration_days": 5, "dose": "5 ml"}, None),
        ({"morning": 1}, None),
    ],
)
def test_units_per_course(kw, units):
    assert units_per_course(MedicineRecord(name_as_written="x", confidence=SURE, **kw)) == units


def test_cheaper_brand_with_saving_for_the_course(conn):
    rec = MedicineRecord(
        name_as_written="Dolo 650", morning=1, night=1, duration_days=5, confidence=SURE
    )
    options = cheaper_options(conn, product(conn, "1"), rec)
    assert [o.product.name for o in options] == ["Pacimol 650 Tablet"]
    # Dolo 34.27/15 = 2.285 a tablet, Pacimol 15/15 = 1.00: about 1.28 saved per tablet.
    assert options[0].saving_per_unit == pytest.approx(1.28, abs=0.01)
    assert options[0].saving_for_course == pytest.approx(12.85, abs=0.05)


def test_nothing_cheaper_than_the_cheapest(conn):
    rec = MedicineRecord(name_as_written="Pacimol", confidence=SURE)
    assert cheaper_options(conn, product(conn, "2"), rec) == []


def test_jan_aushadhi_availability(conn):
    assert jan_aushadhi(conn, product(conn, "1")).drug_code == "2"
    assert jan_aushadhi(conn, product(conn, "3")) is None


def test_implausibly_cheap_outliers_are_dropped():
    from prescription_explained.alternatives import cheaper_options as options_for
    from prescription_explained.models import Product, Salt

    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    salts = '[{"name": "amoxicillin", "strength": "500mg"}]'
    prices = {"main": 220.0, "a": 200.0, "b": 190.0, "c": 180.0, "d": 150.0, "e": 60.0, "bad": 7.0}
    for pid, price in prices.items():
        c.execute(
            "INSERT INTO products (id, name, name_lower, first_word, price, pack, units, form, "
            "salts_json, salts_key, moiety_key, names_key, composition_complete, discontinued) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,0)",
            (pid, pid, pid, pid, price, "strip of 10 tablets", 10, "tablet", salts,
             "amoxicillin:500mg", "amoxicillin:500mg", "amoxicillin"),
        )  # fmt: skip
    main = Product(id="main", name="main", price=220, units=10, form="tablet",
                   salts=[Salt(name="amoxicillin", strength="500mg")])  # fmt: skip
    rec = MedicineRecord(name_as_written="x", confidence=SURE)
    names = [o.product.name for o in options_for(c, main, rec, k=10)]
    assert "bad" not in names and names[0] == "e"
