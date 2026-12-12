"""Cheaper medicines with the same ingredients, and Jan Aushadhi availability."""

import re
import sqlite3
import statistics

from prescription_explained.data.composition import moiety_key, salts_key
from prescription_explained.data.store import PRODUCT_COLUMNS, product_from_row
from prescription_explained.models import Alternative, JanAushadhiItem, MedicineRecord, Product

# Prices below this per tablet are almost always data errors in the source dataset.
MIN_PLAUSIBLE_PER_UNIT = 0.1
# A brand under a tenth of the usual price for its composition is a data error, not a deal:
# amoxicillin-clavulanate listed at 0.70 a tablet against a median of 20. Real cheap generics,
# such as pantoprazole at 0.74 against 5.80, stay above it.
MIN_SHARE_OF_MEDIAN = 0.1
MIN_PRODUCTS_FOR_MEDIAN = 5


def units_per_course(record: MedicineRecord) -> float | None:
    """Tablets or capsules the prescription uses, when dose, timing and days are known."""
    per_day = record.morning + record.afternoon + record.night
    if not per_day or not record.duration_days:
        return None
    per_dose = 1.0
    if record.dose:
        m = re.match(r"\s*(\d+)\s*/\s*(\d+)|\s*(\d+(?:\.\d+)?)", record.dose)
        if m and m.group(1):
            per_dose = int(m.group(1)) / int(m.group(2))
        elif m and m.group(3):
            per_dose = float(m.group(3))
        if re.search(r"\bml\b", record.dose, re.I):
            return None  # liquids are priced per bottle, not per dose
    return per_dose * per_day * record.duration_days


def cheaper_options(
    conn: sqlite3.Connection, product: Product, record: MedicineRecord, k: int = 3
) -> list[Alternative]:
    """Up to k cheapest countable products with the same salts, strengths and form."""
    rows = conn.execute(
        f"SELECT {PRODUCT_COLUMNS} FROM products WHERE salts_key = ? AND discontinued = 0 "
        "AND units > 0 AND price IS NOT NULL",
        (salts_key(product.salts),),
    ).fetchall()
    options = [product_from_row(r) for r in rows if r["id"] != product.id]
    if product.form:
        options = [o for o in options if o.form == product.form]
    options = [o for o in options if (o.price_per_unit or 0) >= MIN_PLAUSIBLE_PER_UNIT]
    if len(options) >= MIN_PRODUCTS_FOR_MEDIAN:
        floor = statistics.median(o.price_per_unit for o in options) * MIN_SHARE_OF_MEDIAN
        options = [o for o in options if o.price_per_unit >= floor]
    current = product.price_per_unit
    if current is not None:
        options = [o for o in options if o.price_per_unit < current * 0.9]
    options.sort(key=lambda o: o.price_per_unit)
    units = units_per_course(record)
    out = []
    for o in options[:k]:
        per_unit = current - o.price_per_unit if current is not None else None
        out.append(
            Alternative(
                product=o,
                saving_per_unit=round(per_unit, 2) if per_unit is not None else None,
                saving_for_course=round(per_unit * units, 2) if per_unit and units else None,
            )
        )
    return out


def jan_aushadhi(conn: sqlite3.Connection, product: Product) -> JanAushadhiItem | None:
    row = conn.execute(
        "SELECT drug_code, name, unit_size FROM jan_aushadhi WHERE moiety_key = ? LIMIT 1",
        (moiety_key(product.salts),),
    ).fetchone()
    return JanAushadhiItem(drug_code=row[0], name=row[1], unit_size=row[2]) if row else None
