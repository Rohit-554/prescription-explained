"""Finds the medicine a prescription line refers to.

Candidates come from three routes: a fuzzy match on the brand word, trigram substring
search on full names, and the salt name for prescriptions written generically. Every
candidate is then scored the same way, using how well the name matches, whether the
strength written matches, and whether the dosage form fits.
"""

import re
import sqlite3
from dataclasses import dataclass, field
from functools import cached_property

from rapidfuzz import fuzz, process

from prescription_explained.data.composition import moiety, normalize_strength
from prescription_explained.data.store import PRODUCT_COLUMNS, product_from_row
from prescription_explained.models import Product, Salt

_PREFIX = re.compile(
    r"^(?:tab|tabs|tablet|cap|caps|capsule|syp|syrup|inj|injection|susp|oint|gel|drops?|t|c)"
    r"\b\.?\s*",
    re.I,
)
_PREFIX_FORM = {
    "tab": "tablet", "tabs": "tablet", "tablet": "tablet", "t": "tablet",
    "cap": "capsule", "caps": "capsule", "capsule": "capsule", "c": "capsule",
    "syp": "syrup", "syrup": "syrup", "inj": "injection", "injection": "injection",
}  # fmt: skip
_FORM_WORDS = re.compile(
    r"\b(tablets?|capsules?|syrup|suspension|injection|cream|gel|ointment|drops?|dt|sr|er|"
    r"md|cr|xr|mr|pr|soft|gelatin|oral|dry|"
    # Flavours and age labels do not change the ingredients; strengths are compared separately.
    r"paediatric|pediatric|strawberry|orange|mango|mint|peppermint|vanilla|banana|pineapple|"
    r"cherry|raspberry|lemon|sugar|free|flavour|flavor)\b"
)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class Query:
    raw: str
    text: str
    brand_word: str
    numbers: set[str]
    form: str | None

    @classmethod
    def parse(cls, written: str) -> "Query":
        t = " ".join(written.lower().split())
        form = None
        m = _PREFIX.match(t)
        if m:
            form = _PREFIX_FORM.get(m.group(0).strip(" .").lower())
            t = t[m.end() :]
        # Handwriting readers often confuse O and 0 inside numbers: "65O" means 650.
        t = re.sub(
            r"\b(\d+)[o]+\b", lambda x: x.group(1) + "0" * (len(x.group(0)) - len(x.group(1))), t
        )
        # The brand word keeps joined parts, so "pan-d" stays "pand" as in the database.
        words = re.findall(r"[a-z][a-z0-9-]*", t)
        brand = re.sub(r"[^a-z0-9]", "", words[0]) if words else ""
        t = t.replace("-", " ")
        return cls(written, t, brand, set(_NUMBER.findall(t)), form)


@dataclass
class Candidate:
    product: Product
    score: float
    route: str


@dataclass
class MatchResult:
    query: Query
    candidates: list[Candidate] = field(default_factory=list)

    @property
    def best(self) -> Candidate | None:
        return self.candidates[0] if self.candidates else None

    @property
    def confidence(self) -> float:
        """High when the top candidate is strong and no close rival has different salts."""
        if not self.candidates:
            return 0.0
        top = self.candidates[0]
        key = _salts_key(top.product)
        for other in self.candidates[1:]:
            if _salts_key(other.product) != key and top.score - other.score < 0.08:
                return round(min(1.0, top.score) * 0.6, 3)
        return round(min(1.0, top.score), 3)


def _salts_key(p: Product) -> str:
    """Ingredients and amount per unit; '4mg' and '4mg/2ml' count as the same medicine."""
    return "+".join(
        sorted(f"{moiety(s.name)}:{(s.strength or '?').split('/')[0]}" for s in p.salts)
    )


def _numbers_of(name_lower: str, salts: list[Salt]) -> set[str]:
    nums = set(_NUMBER.findall(name_lower))
    for s in salts:
        nums |= set(_NUMBER.findall(s.strength or ""))
    return nums


class Matcher:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    @cached_property
    def _brand_words(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT DISTINCT first_word FROM products")]

    @cached_property
    def _salt_names(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT name FROM salts")]

    def _rows(self, sql: str, args: tuple) -> list[sqlite3.Row]:
        return self.conn.execute(
            f"SELECT {PRODUCT_COLUMNS} FROM products WHERE {sql}", args
        ).fetchall()

    def _brand_candidates(self, q: Query) -> dict[str, tuple[sqlite3.Row, float]]:
        found: dict[str, tuple[sqlite3.Row, float]] = {}
        if len(q.brand_word) < 2:
            return found
        words = process.extract(
            q.brand_word, self._brand_words, scorer=fuzz.ratio, limit=6, score_cutoff=70
        )
        for word, word_score, _ in words:
            for row in self._rows("first_word = ? LIMIT 400", (word,)):
                found[row["id"]] = (row, word_score / 100)
        return found

    def _substring_candidates(self, q: Query) -> dict[str, tuple[sqlite3.Row, float]]:
        found: dict[str, tuple[sqlite3.Row, float]] = {}
        terms = [w for w in re.findall(r"[a-z]{4,}", q.text)][:3]
        for term in terms:
            rows = self.conn.execute(
                f"SELECT {PRODUCT_COLUMNS} FROM products WHERE rowid IN ("
                "SELECT rowid FROM products_fts WHERE products_fts MATCH ? "
                "ORDER BY rank LIMIT 100)",
                (f'"{term}"',),
            ).fetchall()
            for row in rows:
                found.setdefault(row["id"], (row, 0.7))
        return found

    def _generic_candidates(self, q: Query) -> list[Candidate]:
        name = _NUMBER.sub(" ", _FORM_WORDS.sub(" ", q.text))
        name = " ".join(re.sub(r"\b(mg|mcg|ml|g|iu)\b", " ", name).split())
        if len(name) < 4:
            return []
        hit = process.extractOne(moiety(name), self._salt_names, scorer=fuzz.ratio, score_cutoff=88)
        if not hit:
            return []
        salt, salt_score, _ = hit
        strength = None
        if q.numbers:
            unit = re.search(r"\d+(?:\.\d+)?\s*(mcg|mg|g|ml|iu)", q.text)
            strength = normalize_strength(
                f"{max(q.numbers, key=len)}{unit.group(1) if unit else 'mg'}"
            )
        rows = self._rows("names_key = ? AND discontinued = 0", (salt,))
        same = [r for r in rows if strength is None or f"{salt}:{strength}" == r["salts_key"]]
        if not same:
            return []
        generic = Product(
            id=f"generic:{salt}:{strength or '?'}",
            name=f"{salt.title()} {strength or ''}".strip() + " (generic)",
            salts=[Salt(name=salt, strength=strength)],
        )
        score = salt_score / 100 * (1.1 if strength else 0.85)
        return [Candidate(generic, round(score, 3), "generic")]

    def _score(self, q: Query, row: sqlite3.Row, route_score: float) -> float:
        product_name = " ".join(_FORM_WORDS.sub(" ", row["name_lower"].replace("-", " ")).split())
        # token_set forgives the form words a prescription leaves out; token_sort penalises
        # extra words in the product name, so "Atorva 10" does not settle on "Atorva Gold 10".
        name_score = (
            fuzz.token_set_ratio(q.text, product_name) + fuzz.token_sort_ratio(q.text, product_name)
        ) / 200
        score = 0.45 * route_score + 0.4 * name_score
        if _bare(product_name) == _bare(q.text):
            score += 0.1  # the name as written, apart from form and units
        # Suffixes like "M", "D", "TX" or "AV" change the ingredients, so every written word
        # should appear in the name, and the name should not add words that were not written.
        q_words, p_words = _words(q.text), _words(product_name)
        missing = sum(1 for w in q_words if not _has_word(p_words, w))
        extra = sum(1 for w in p_words if not _has_word(q_words, w))
        score -= 0.12 * missing + 0.08 * extra
        if q.numbers:
            nums = _numbers_of(row["name_lower"], [Salt(**s) for s in _salts(row)])
            if q.numbers <= nums:
                score += 0.15
            elif q.numbers & nums:
                score += 0.05
            else:
                score -= 0.2
        else:
            score += 0.1
        if q.form and row["form"] and _form_group(q.form) != _form_group(row["form"]):
            score -= 0.3  # a written form outweighs a name match: syrup doses are per 5 ml
        elif not q.form and row["form"] in ("tablet", "capsule"):
            score += 0.03  # adults are usually prescribed tablets unless a form is written
        if row["discontinued"]:
            score -= 0.05
        return max(0.0, score)  # uncapped, so close rivals stay distinguishable

    def match(self, written: str, k: int = 5) -> MatchResult:
        q = Query.parse(written)
        pool = self._substring_candidates(q)
        pool.update(self._brand_candidates(q))
        scored = [
            Candidate(product_from_row(row), round(self._score(q, row, rs), 3), "brand")
            for row, rs in pool.values()
        ]
        scored += self._generic_candidates(q)
        scored.sort(key=lambda c: (-c.score, c.product.discontinued, c.product.name))
        unique, seen = [], set()
        for c in scored:
            if c.product.name.lower() in seen:
                continue
            seen.add(c.product.name.lower())
            unique.append(c)
        return MatchResult(q, unique[:k])


def _words(text: str) -> list[str]:
    return [w for w in _bare(text).split() if not _NUMBER.fullmatch(w)]


def _has_word(words: list[str], word: str) -> bool:
    # Long words tolerate misspelling; short suffixes such as "m" or "av" must match exactly.
    if len(word) <= 3:
        return word in words
    return any(fuzz.ratio(word, w) >= 80 for w in words)


def _bare(text: str) -> str:
    """Name without form words or units, so 'mox 500mg capsule' equals 'mox 500'."""
    text = re.sub(r"(\d)\s*(mg|mcg|gm|g|ml|iu)\b", r"\1", text)
    return " ".join(_FORM_WORDS.sub(" ", text).split())


def _form_group(form: str) -> str:
    return {"suspension": "syrup", "oral suspension": "syrup", "dry syrup": "syrup"}.get(form, form)


def _salts(row: sqlite3.Row) -> list[dict]:
    import json

    return json.loads(row["salts_json"])
