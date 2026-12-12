"""Fetches the documents that explanations and warnings are allowed to cite."""

import json
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from loguru import logger

from prescription_explained.data.composition import names_key
from prescription_explained.models import Salt, Source

FDA_URL = "https://api.fda.gov/drug/label.json"
DAILYMED_URL = "https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={}"
CACHE_DAYS = 30

# Indian (INN/BAN) names that US labels file under another name.
US_NAMES = {
    "paracetamol": "acetaminophen",
    "salbutamol": "albuterol",
    "levosalbutamol": "levalbuterol",
    "thyroxine": "levothyroxine",
    "glyceryl trinitrate": "nitroglycerin",
    "adrenaline": "epinephrine",
    "noradrenaline": "norepinephrine",
    "frusemide": "furosemide",
    "lignocaine": "lidocaine",
    "ciclosporin": "cyclosporine",
    "rifampicin": "rifampin",
    "dicyclomine": "dicyclomine hydrochloride",
}

# Label sections, in the order they are worth reading. Dosage is left out on purpose:
# the app explains the doctor's dose and never suggests one.
SECTIONS = {
    "indications_and_usage": "What it is used for",
    "boxed_warning": "Boxed warning",
    "warnings_and_cautions": "Warnings",
    "warnings": "Warnings",
    "contraindications": "Do not use if",
    "drug_interactions": "Interactions",
    "do_not_use": "Do not use",
    "ask_doctor": "Ask a doctor before use if",
    "ask_doctor_or_pharmacist": "Ask a doctor or pharmacist before use if",
    "pregnancy_or_breast_feeding": "Pregnancy or breast-feeding",
    "adverse_reactions": "Side effects",
}
MAX_SECTION_CHARS = 2500


def dataset_source(conn: sqlite3.Connection, salts: list[Salt]) -> Source | None:
    """The Indian dataset's description for this set of ingredients, if it has one."""
    key = names_key(salts)
    row = conn.execute(
        "SELECT source_product_name, description, side_effects, interactions_json "
        "FROM salt_info WHERE names_key = ?",
        (key,),
    ).fetchone()
    if not row:
        return None
    name, description, side_effects, interactions = row
    # The entry was written for one brand; the user may hold another with the same salts.
    parts = [(description or "").replace(name, "This medicine")]
    if side_effects:
        parts.append(f"Common side effects: {side_effects.replace(',', ', ')}.")
    if interactions:
        try:
            data = json.loads(interactions)
            pairs = [
                f"{d} ({e.lower()})" for d, e in zip(data["drug"], data["effect"], strict=False)
            ]
            if pairs:
                parts.append("Interacts with: " + "; ".join(pairs) + ".")
        except (ValueError, KeyError):
            pass
    return Source(
        id=f"entry:{key}",
        kind="medicine-entry",
        # Named by ingredients: the brand it was written for is not the one the user holds.
        title=f"Indian Medicine Dataset entry for {' + '.join(s.name.title() for s in salts)}",
        text="\n".join(p for p in parts if p),
    )


class LabelClient:
    """openFDA drug labels by ingredient, cached in SQLite."""

    def __init__(self, cache_path: Path, fetch=None):
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache = sqlite3.connect(cache_path, check_same_thread=False)
        self.cache.execute(
            "CREATE TABLE IF NOT EXISTS fda_labels (salt TEXT PRIMARY KEY, body TEXT, fetched REAL)"
        )
        self._fetch = fetch or _http_get
        self._lock = threading.Lock()  # lookups run in parallel threads; SQLite needs one writer

    def sources(self, salt: str) -> list[Source]:
        label = self._label(salt)
        if not label:
            return []
        set_id = label.get("set_id", "")
        brand = ", ".join(label.get("openfda", {}).get("brand_name", [])[:2])
        out = []
        for field, heading in SECTIONS.items():
            text = " ".join(label.get(field, []))[:MAX_SECTION_CHARS].strip()
            if text:
                out.append(
                    Source(
                        id=f"fda:{salt}:{field}",
                        kind="fda-label",
                        title=f"US label for {salt} ({brand or 'generic'}): {heading}",
                        text=text,
                        url=DAILYMED_URL.format(set_id) if set_id else None,
                    )
                )
        return out

    def _label(self, salt: str) -> dict | None:
        with self._lock:
            row = self.cache.execute("SELECT body, fetched FROM fda_labels WHERE salt = ?", (salt,))
            hit = row.fetchone()
        if hit and time.time() - hit[1] < CACHE_DAYS * 86400:
            return json.loads(hit[0]) if hit[0] else None
        label = self._lookup(US_NAMES.get(salt, salt))
        with self._lock, self.cache:
            self.cache.execute(
                "INSERT OR REPLACE INTO fda_labels VALUES (?,?,?)",
                (salt, json.dumps(label) if label else None, time.time()),
            )
        return label

    def _lookup(self, us_name: str) -> dict | None:
        # Single-ingredient labels only, prescription labels first; combinations would
        # attribute another drug's warnings to this one.
        try:
            results = self._fetch(f'openfda.generic_name.exact:"{us_name.upper()}"')
            if not results:
                # Labels often add the salt form: "LEVOTHYROXINE SODIUM" for levothyroxine.
                results = [
                    r
                    for r in self._fetch(f'openfda.generic_name:"{us_name}"')
                    if r.get("openfda", {}).get("generic_name", [""])[0].lower().startswith(us_name)
                ]
        except Exception as e:  # network or rate limit: explain from the dataset alone
            logger.warning(f"openFDA lookup failed for {us_name}: {type(e).__name__}")
            return None
        single = [r for r in results if len(r.get("openfda", {}).get("generic_name", [])) == 1]
        single.sort(
            key=lambda r: r["openfda"].get("product_type", [""])[0] != "HUMAN PRESCRIPTION DRUG"
        )
        return single[0] if single else None


def _http_get(query: str) -> list[dict]:
    url = f"{FDA_URL}?{urllib.parse.urlencode({'search': query, 'limit': 10})}"
    req = urllib.request.Request(url, headers={"User-Agent": "prescription-explained"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r).get("results", [])
    except urllib.error.HTTPError as e:
        if e.code == 404:  # openFDA answers 404 when nothing matches
            return []
        raise
