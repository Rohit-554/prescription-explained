import pytest

from prescription_explained.data.composition import (
    moiety_key,
    names_key,
    normalize_salt,
    normalize_strength,
    pack_units,
    parse_dataset_composition,
    parse_generic_name,
    salts_key,
)
from prescription_explained.models import Salt


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Paracetamol/Acetaminophen ", "paracetamol"),
        ("Amoxycillin", "amoxicillin"),
        ("Methylcobalamin/Mecobalamin", "methylcobalamin"),
        ("Clavulanic Acid", "clavulanic acid"),
        ("Pantoprazole IP", "pantoprazole"),
    ],
)
def test_normalize_salt(raw, expected):
    assert normalize_salt(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("500mg", "500mg"),
        ("1% w/w", "1%w/w"),
        ("50mg/5ml", "50mg/5ml"),
        ("NA", None),
        ("1 gm", "1g"),
    ],
)
def test_normalize_strength(raw, expected):
    assert normalize_strength(raw) == expected


def test_dataset_composition_with_two_salts():
    salts = parse_dataset_composition("Amoxycillin  (500mg) +  Clavulanic Acid (125mg)")
    assert salts == [
        Salt(name="amoxicillin", strength="500mg"),
        Salt(name="clavulanic acid", strength="125mg"),
    ]


def test_keys_ignore_order_and_spelling():
    a = parse_dataset_composition("Paracetamol (325mg) + Aceclofenac (100mg)")
    b = parse_dataset_composition("Aceclofenac (100mg) + Paracetamol/Acetaminophen (325mg)")
    assert salts_key(a) == salts_key(b) == "aceclofenac:100mg+paracetamol:325mg"
    assert names_key(a) == "aceclofenac+paracetamol"


@pytest.mark.parametrize(
    "label, units",
    [("strip of 15 tablets", 15), ("strip of 10 capsule sr", 10), ("bottle of 60 ml Syrup", None)],
)
def test_pack_units(label, units):
    assert pack_units(label) == units


@pytest.mark.parametrize(
    "name, expected, form",
    [
        (
            "Aceclofenac 100mg and Paracetamol 325mg Tablets",
            "aceclofenac:100mg+paracetamol:325mg",
            "tablet",
        ),
        ("Aceclofenac Tablets IP 100 mg", "aceclofenac:100mg", "tablet"),
        ("Pregabalin Capsules IP 75 mg", "pregabalin:75mg", "capsule"),
        ("Aspirin Gastro-resistant Tablets IP 150 mg", "aspirin:150mg", "tablet"),
        (
            "Chlorzoxazone 500mg, Diclofenac 50mg and Paracetamol 325mg Tablets",
            "chlorzoxazone:500mg+diclofenac:50mg+paracetamol:325mg",
            "tablet",
        ),
        ("Diclofenac Sodium Injection IP 25mg per ml", "diclofenac:25mg/ml", "injection"),
        ("Terazosin (2Mg) Tab", "terazosin:2mg", "tablet"),
        (
            "Amoxycillin 500mg and Potassium Clavulanate 125mg Tablets IP",
            "amoxicillin:500mg+clavulanic acid:125mg",
            "tablet",
        ),
        ("Rabeprazole Sodium (20Mg) Tab", "rabeprazole:20mg", "tablet"),
        ("Diclofenac Gel IP 1.16%w/w (Diclofenac Diethylamine)", "diclofenac:1.16%w/w", "gel"),
        (
            "Ceftriaxone 500mg and Sulbactam 250mg Injection",
            "ceftriaxone:500mg+sulbactam:250mg",
            "injection",
        ),
    ],
)
def test_parse_generic_name(name, expected, form):
    salts, f = parse_generic_name(name)
    assert moiety_key(salts) == expected
    assert f == form
