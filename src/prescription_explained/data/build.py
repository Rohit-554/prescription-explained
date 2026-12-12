"""Downloads the open datasets and builds the SQLite medicine database.

Run with `uv run prescription-explained-build-db`.
"""

import csv
import json
import sqlite3
import urllib.request
from pathlib import Path

import pdfplumber
from loguru import logger

from prescription_explained.config import load_settings
from prescription_explained.data.composition import (
    detect_form,
    first_word,
    moiety,
    moiety_key,
    names_key,
    pack_units,
    parse_dataset_composition,
    parse_generic_name,
    salts_key,
)

MEDICINES_URL = (
    "https://raw.githubusercontent.com/junioralive/Indian-Medicine-Dataset/main/DATA/"
    "updated_indian_medicine_data.csv"
)
JAN_AUSHADHI_URL = (
    "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/feb/doc202626781701.pdf"
)

SCHEMA = """
CREATE TABLE products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_lower TEXT NOT NULL,
    first_word TEXT NOT NULL,
    manufacturer TEXT,
    price REAL,
    pack TEXT,
    units INTEGER,
    form TEXT,
    salts_json TEXT NOT NULL,
    salts_key TEXT NOT NULL,
    moiety_key TEXT NOT NULL,
    names_key TEXT NOT NULL,
    composition_complete INTEGER NOT NULL,
    discontinued INTEGER NOT NULL
);
CREATE INDEX products_salts ON products(salts_key);
CREATE INDEX products_moiety ON products(moiety_key);
CREATE INDEX products_names ON products(names_key);
CREATE INDEX products_first_word ON products(first_word);

-- Substring search on names, tolerant of partial words.
CREATE VIRTUAL TABLE products_fts USING fts5(
    name_lower, content='products', content_rowid='rowid', tokenize='trigram'
);

-- Every distinct active ingredient, for prescriptions that name the salt instead of a brand.
CREATE TABLE salts (name TEXT PRIMARY KEY);

-- Description, side effects and interactions, shared by every brand with the same salts.
CREATE TABLE salt_info (
    names_key TEXT PRIMARY KEY,
    source_product_id TEXT NOT NULL,
    source_product_name TEXT NOT NULL,
    description TEXT,
    side_effects TEXT,
    interactions_json TEXT
);

CREATE TABLE jan_aushadhi (
    drug_code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    unit_size TEXT,
    form TEXT,
    salts_json TEXT NOT NULL,
    moiety_key TEXT NOT NULL
);
CREATE INDEX jan_aushadhi_moiety ON jan_aushadhi(moiety_key);

CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
"""


def download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"Downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "prescription-explained-data-build"})
    with urllib.request.urlopen(req, timeout=120) as r:
        dest.write_bytes(r.read())
    return dest


def _salts_json(salts) -> str:
    return json.dumps([s.model_dump() for s in salts])


def load_products(conn: sqlite3.Connection, path: Path) -> int:
    csv.field_size_limit(2**31 - 1)  # descriptions are long; sys.maxsize overflows on Windows
    rows = 0
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            full = r.get("salt_composition", "").strip()
            if full:
                salts, complete = parse_dataset_composition(full), True
            else:
                parts = [r["short_composition1"], r["short_composition2"]]
                salts = parse_dataset_composition("+".join(p for p in parts if p.strip()))
                # The short columns hold at most two salts, so a two-salt row may be cut short.
                complete = len(salts) < 2
            if not salts:
                continue
            name_lower = " ".join(r["name"].lower().split())
            try:
                price = float(r["price"])
            except (KeyError, ValueError):
                price = None
            conn.execute(
                "INSERT OR REPLACE INTO products VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r["id"],
                    r["name"].strip(),
                    name_lower,
                    first_word(name_lower),
                    r["manufacturer_name"].strip() or None,
                    price,
                    r["pack_size_label"].strip() or None,
                    pack_units(r["pack_size_label"]),
                    detect_form(f"{r['name']} {r['pack_size_label']}"),
                    _salts_json(salts),
                    salts_key(salts),
                    moiety_key(salts),
                    names_key(salts),
                    int(complete),
                    int(r["Is_discontinued"].strip().upper() == "TRUE"),
                ),
            )
            if r.get("medicine_desc", "").strip():
                conn.execute(
                    "INSERT OR IGNORE INTO salt_info VALUES (?,?,?,?,?,?)",
                    (
                        names_key(salts),
                        r["id"],
                        r["name"].strip(),
                        r["medicine_desc"].strip(),
                        r.get("side_effects", "").strip() or None,
                        r.get("drug_interactions", "").strip() or None,
                    ),
                )
            conn.executemany(
                "INSERT OR IGNORE INTO salts VALUES (?)", [(moiety(s.name),) for s in salts]
            )
            rows += 1
    conn.execute("INSERT INTO products_fts(products_fts) VALUES ('rebuild')")
    return rows


def read_jan_aushadhi(path: Path) -> list[list[str]]:
    """Returns (drug code, generic name, unit size) rows from the PMBJP annexure PDF."""
    items = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                for row in table:
                    cells = [" ".join(c.split()) for c in row if c and c.strip()]
                    if len(cells) >= 4 and cells[0].isdigit() and cells[1].isdigit():
                        items.append([cells[1], " ".join(cells[2:-1]), cells[-1]])
                    elif items and cells and not cells[0].isdigit() and cells[0] != "S. No.":
                        # Long names wrap onto rows that have no serial number.
                        items[-1][1] += " " + " ".join(cells)
    return items


def load_jan_aushadhi(conn: sqlite3.Connection, path: Path) -> tuple[int, int]:
    loaded = parsed = 0
    for code, name, unit in read_jan_aushadhi(path):
        salts, form = parse_generic_name(name)
        loaded += 1
        if salts and all(s.strength for s in salts):
            parsed += 1
        conn.execute(
            "INSERT OR REPLACE INTO jan_aushadhi VALUES (?,?,?,?,?,?)",
            (code, name, unit, form, _salts_json(salts), moiety_key(salts)),
        )
    return loaded, parsed


def build(db_path: Path, raw_dir: Path) -> None:
    medicines = download(MEDICINES_URL, raw_dir / "updated_indian_medicine_data.csv")
    jan = download(JAN_AUSHADHI_URL, raw_dir / "pmbjp_products.pdf")
    tmp = db_path.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp)
    conn.executescript(SCHEMA)
    with conn:
        n = load_products(conn, medicines)
        logger.info(f"Loaded {n} products")
        loaded, parsed = load_jan_aushadhi(conn, jan)
        logger.info(f"Loaded {loaded} Jan Aushadhi items, {parsed} with every strength parsed")
        conn.executemany(
            "INSERT INTO meta VALUES (?,?)",
            [("medicines_source", MEDICINES_URL), ("jan_aushadhi_source", JAN_AUSHADHI_URL)],
        )
    conn.close()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp.replace(db_path)
    logger.info(f"Built {db_path}")


def main() -> None:
    settings = load_settings()
    build(settings.db_path, settings.db_path.parent / "raw")


if __name__ == "__main__":
    main()
