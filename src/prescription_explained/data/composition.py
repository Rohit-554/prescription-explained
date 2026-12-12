"""Normalises salt names, strengths and pack sizes so different sources compare equal."""

import re

from prescription_explained.models import Salt

# Spellings that name the same ingredient. Keys and values are normalised forms.
SYNONYMS = {
    "acetaminophen": "paracetamol",
    "amoxycillin": "amoxicillin",
    "mecobalamin": "methylcobalamin",
    "tazobactum": "tazobactam",
    "ursodiol": "ursodeoxycholic acid",
    "salbutamol sulphate": "salbutamol",
    "frusemide": "furosemide",
    "lignocaine": "lidocaine",
    "cyclosporin": "ciclosporin",
    "nicoumalone": "acenocoumarol",
    "valproate": "sodium valproate",
}

# Same active part, named by acid or by salt. Applied after counter-ions are dropped.
MOIETY_SYNONYMS = {
    "clavulanate": "clavulanic acid",
    "valproate": "valproic acid",
    "sodium valproate": "valproic acid",
    "mefenamate": "mefenamic acid",
    "esomeprazole magnesium": "esomeprazole",
}

# Counter-ions dropped for the looser "moiety" key, so "Diclofenac Sodium" meets "Diclofenac".
_COUNTER_IONS = re.compile(
    r"\b(sodium|potassium|calcium|magnesium|hydrochloride|hcl|maleate|sulphate|sulfate|"
    r"besylate|besilate|mesylate|tartrate|succinate|citrate|phosphate|bromide|acetate|"
    r"fumarate|dihydrate|trihydrate|monohydrate|anhydrous|diethylamine)\b"
)
_PHARMACOPOEIA = re.compile(r"\b(ip|bp|usp|ph\.?\s*eur)\b\.?")
_SPACES = re.compile(r"\s+")


def normalize_salt(name: str) -> str:
    n = name.lower().replace("\u00a0", " ")
    n = re.sub(r"\([^)]*\)", " ", n)
    n = n.split("/")[0]  # "paracetamol/acetaminophen" names one salt twice
    n = _PHARMACOPOEIA.sub(" ", n)
    n = _SPACES.sub(" ", n).strip(" .,-")
    return SYNONYMS.get(n, n)


def moiety(name: str) -> str:
    m = _SPACES.sub(" ", _COUNTER_IONS.sub(" ", normalize_salt(name))).strip()
    return MOIETY_SYNONYMS.get(m, m)


def first_word(name_lower: str) -> str:
    """The brand word, e.g. 'dolo' for 'dolo 650 tablet'."""
    word = name_lower.split(" ", 1)[0]
    return re.sub(r"[^a-z0-9]", "", word)


def normalize_strength(raw: str | None) -> str | None:
    if not raw:
        return None
    s = raw.lower().replace("µg", "mcg").replace(" ", "")
    s = re.sub(r"(\d)gm\b", r"\1g", s)
    s = s.replace("per", "/")
    if s in {"na", "n/a", "-", ""}:
        return None
    return s


def salts_key(salts: list[Salt]) -> str:
    """Exact equivalence: same salts at the same strengths."""
    return "+".join(sorted(f"{s.name}:{s.strength or '?'}" for s in salts))


def moiety_key(salts: list[Salt]) -> str:
    """Loose equivalence for matching across sources: active parts and strengths only."""
    return "+".join(sorted(f"{moiety(s.name)}:{s.strength or '?'}" for s in salts))


def names_key(salts: list[Salt]) -> str:
    """Same ingredients at any strength; label facts are shared at this level."""
    return "+".join(sorted({moiety(s.name) for s in salts}))


_DATASET_PART = re.compile(r"^(?P<name>.*?)\s*\((?P<strength>[^)]*)\)\s*$")


def parse_dataset_composition(text: str) -> list[Salt]:
    """Parses 'Amoxycillin (500mg) + Clavulanic Acid (125mg)'."""
    salts = []
    for part in text.split("+"):
        part = part.strip()
        if not part:
            continue
        m = _DATASET_PART.match(part)
        name, strength = (m["name"], m["strength"]) if m else (part, None)
        salts.append(Salt(name=normalize_salt(name), strength=normalize_strength(strength)))
    return salts


_COUNTABLE = re.compile(
    r"^(?:strip|bottle|box|pack|blister)\s+of\s+(\d+)\s+"
    r"(tablet|capsule|soft gelatin capsule|softgel|lozenge|sachet)",
    re.I,
)


def pack_units(label: str) -> int | None:
    """Units in a pack of countable doses, e.g. 15 for 'strip of 15 tablets'."""
    m = _COUNTABLE.match(label.strip())
    return int(m.group(1)) if m else None


FORMS = [
    "oral suspension", "dry syrup", "eye drops", "eye drop", "ear drops", "nasal spray",
    "tablets", "tablet", "capsules", "capsule", "injection", "syrup", "suspension", "drops",
    "cream", "ointment", "gel", "lotion", "powder", "solution", "inhaler", "respules",
    "sachet", "infusion", "spray", "soap", "shampoo", "suppositories",
    "tab", "cap", "inj", "syp", "susp", "strips", "strip", "nail lacquer", "facewash",
    "face wash", "mouthwash", "dusting powder", "jar", "pouch", "rotacaps", "inhalation",
    "monocarton", "mdi", "inhaler", "transcaps",
]  # fmt: skip
_SHORT_FORMS = {
    "tab": "tablet",
    "cap": "capsule",
    "inj": "injection",
    "syp": "syrup",
    "susp": "suspension",
}
_QUALIFIERS = re.compile(
    r"\b(ip|bp|usp|gastro[- ]resistant|prolonged[- ]release|sustained[- ]release|"
    r"extended[- ]release|modified[- ]release|controlled[- ]release|delayed[- ]release|"
    r"dispersible|film[- ]coated|enteric[- ]coated|paediatric|pediatric|oral|chewable|"
    r"orally disintegrating|oral disintegrating|disintegrating|uncoated|for|vial|ampoule|with|wfi|"
    r"sr|er|xr|dt|md|controlled|prolonged|extended|sustained|modified|release|intravenous|"
    r"intramuscular|use|combipack of|foaming|kit|of|painless)\b",
    re.I,
)
_STRENGTH = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mg|mcg|µg|gm|g|iu|ml|%\s*w/[wv]|%)"
    r"((?:\s*(?:/|per)\s*(?:\d+(?:\.\d+)?\s*)?(?:ml|g|gm|tablet|dose))?)",
    re.I,
)


def detect_form(text: str) -> str | None:
    t = text.lower()
    for f in FORMS:
        if re.search(rf"\b{f}\b", t):
            if f in _SHORT_FORMS:
                return _SHORT_FORMS[f]
            return f.rstrip("s") if f.endswith(("tablets", "capsules")) else f
    return None


def parse_generic_name(text: str) -> tuple[list[Salt], str | None]:
    """Parses Jan Aushadhi names like 'Aceclofenac 100mg and Paracetamol 325mg Tablets'."""
    form = detect_form(text)
    # "(2Mg)" carries the strength, so unwrap it; other brackets are side notes.
    t = re.sub(r"\(([^)]*\d[^)]*)\)", r" \1 ", text)
    t = re.sub(r"\([^)]*\)", " ", t)
    for f in FORMS:
        t = re.sub(rf"\b{f}\b", " ", t, flags=re.I)
    t = _QUALIFIERS.sub(" ", t)
    salts = []
    t = re.sub(r"per\s+actuation|per\s+puff", " ", t, flags=re.I)
    for piece in re.split(r"\s+and\s+|,|\+|&", t, flags=re.I):
        piece = piece.strip()
        if not piece:
            continue
        m = _STRENGTH.search(piece)
        strength = normalize_strength("".join(m.groups())) if m else None
        name = _STRENGTH.sub(" ", piece)
        name = normalize_salt(re.sub(r"[()&\-]", " ", name))
        if name and not name.isdigit():
            salts.append(Salt(name=name, strength=strength))
    return salts, form
