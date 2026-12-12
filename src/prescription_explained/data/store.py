"""Read access to the medicine database."""

import json
import sqlite3
from pathlib import Path

from prescription_explained.models import Product, Salt

PRODUCT_COLUMNS = (
    "id, name, manufacturer, price, pack, units, form, salts_json, "
    "composition_complete, discontinued, salts_key, name_lower"
)


def connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise FileNotFoundError(
            f"{path} not found. Build it with `uv run prescription-explained-build-db`."
        )
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def product_from_row(row: sqlite3.Row) -> Product:
    return Product(
        id=row["id"],
        name=row["name"],
        manufacturer=row["manufacturer"],
        price=row["price"],
        pack=row["pack"],
        units=row["units"],
        form=row["form"],
        salts=[Salt(**s) for s in json.loads(row["salts_json"])],
        composition_complete=bool(row["composition_complete"]),
        discontinued=bool(row["discontinued"]),
    )
