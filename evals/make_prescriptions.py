# ruff: noqa: E501
"""Generates synthetic prescription images with known answers for the reading evaluation.

The images imitate phone photos of Indian prescriptions: printed or handwriting-style
text, slight rotation, blur and noise. Run with `uv run python evals/make_prescriptions.py`.
Fonts come from Windows; on other systems pass a font directory as the first argument.
"""

import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).with_name("prescriptions")
FONT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Windows/Fonts")

# Each medicine: the line as written, then the expected reading.
PRESCRIPTIONS = [
    {
        "id": "p01",
        "style": "printed",
        "lines": [
            ("Tab. Dolo 650        1-0-1   x 5 days   (after food)",
             {"salts": "paracetamol:650mg", "morning": 1, "afternoon": 0, "night": 1, "days": 5, "food": "after"}),
            ("Cap. Omez 20         1-0-0   x 7 days   (before breakfast)",
             {"salts": "omeprazole:20mg", "morning": 1, "afternoon": 0, "night": 0, "days": 7, "food": "before"}),
            ("Tab. Allegra 120     0-0-1   x 5 days",
             {"salts": "fexofenadine:120mg", "morning": 0, "afternoon": 0, "night": 1, "days": 5, "food": None}),
        ],
    },
    {
        "id": "p02",
        "style": "printed",
        "lines": [
            ("Tab. Augmentin 625 Duo   1-0-1   x 5 days   after meals",
             {"salts": "amoxicillin:500mg+clavulanic acid:125mg", "morning": 1, "afternoon": 0, "night": 1, "days": 5, "food": "after"}),
            ("Tab. Pan 40   1-0-0   x 5 days   empty stomach",
             {"salts": "pantoprazole:40mg", "morning": 1, "afternoon": 0, "night": 0, "days": 5, "food": "before"}),
            ("Tab. Combiflam   SOS for fever or pain",
             {"salts": "ibuprofen:400mg+paracetamol:325mg", "as_needed": True, "days": None, "food": None}),
        ],
    },
    {
        "id": "p03",
        "style": "printed",
        "lines": [
            ("Tab. Telma 40   1-0-0   continue",
             {"salts": "telmisartan:40mg", "morning": 1, "afternoon": 0, "night": 0, "days": None, "food": None}),
            ("Tab. Glycomet 500   1-0-1   after food   x 30 days",
             {"salts": "metformin:500mg", "morning": 1, "afternoon": 0, "night": 1, "days": 30, "food": "after"}),
            ("Tab. Ecosprin 75   0-1-0   after lunch   x 30 days",
             {"salts": "aspirin:75mg", "morning": 0, "afternoon": 1, "night": 0, "days": 30, "food": "after"}),
            ("Tab. Rosuvas 10   0-0-1   x 30 days",
             {"salts": "rosuvastatin:10mg", "morning": 0, "afternoon": 0, "night": 1, "days": 30, "food": None}),
        ],
    },
    {
        "id": "p04",
        "style": "printed",
        "lines": [
            ("Syp. Calpol 250   5 ml   1-1-1   x 3 days",
             {"salts": "paracetamol:250mg/5ml", "morning": 1, "afternoon": 1, "night": 1, "days": 3, "food": None, "dose": "5 ml"}),
            ("Tab. Ondem 4   SOS if vomiting",
             {"salts": "ondansetron:4mg", "as_needed": True, "days": None, "food": None}),
        ],
    },
    {
        "id": "h01",
        "style": "handwritten",
        "lines": [
            ("Tab Dolo 650  1-0-1  x 5d",
             {"salts": "paracetamol:650mg", "morning": 1, "afternoon": 0, "night": 1, "days": 5, "food": None}),
            ("Tab Azithral 500  1-0-0  x 3d",
             {"salts": "azithromycin:500mg", "morning": 1, "afternoon": 0, "night": 0, "days": 3, "food": None}),
            ("Tab Levocet 5  0-0-1  x 5d",
             {"salts": "levocetirizine:5mg", "morning": 0, "afternoon": 0, "night": 1, "days": 5, "food": None}),
        ],
    },
    {
        "id": "h02",
        "style": "handwritten",
        "lines": [
            ("Tab Pan-D  1-0-0  BBF  x 10 days",
             {"salts": "domperidone:30mg+pantoprazole:40mg", "morning": 1, "afternoon": 0, "night": 0, "days": 10, "food": "before"}),
            ("Tab Meftal Spas  SOS  for pain",
             {"salts": "dicyclomine:10mg+mefenamic acid:250mg", "as_needed": True, "days": None, "food": None}),
        ],
    },
    {
        "id": "h03",
        "style": "handwritten",
        "lines": [
            ("Tab Taxim-O 200  1-0-1  x 7 days  AF",
             {"salts": "cefixime:200mg", "morning": 1, "afternoon": 0, "night": 1, "days": 7, "food": "after"}),
            ("Tab Metrogyl 400  1-1-1  x 5 days  AF",
             {"salts": "metronidazole:400mg", "morning": 1, "afternoon": 1, "night": 1, "days": 5, "food": "after"}),
            ("Cap Razo 20  1-0-0  BBF  x 7 days",
             {"salts": "rabeprazole:20mg", "morning": 1, "afternoon": 0, "night": 0, "days": 7, "food": "before"}),
        ],
    },
    {
        "id": "h04",
        "style": "handwritten",
        "lines": [
            ("Tab Thyronorm 50 mcg  1-0-0  empty stomach",
             {"salts": "thyroxine:50mcg", "morning": 1, "afternoon": 0, "night": 0, "days": None, "food": "before"}),
            ("Tab Montair 10  0-0-1  x 14 days",
             {"salts": "montelukast:10mg", "morning": 0, "afternoon": 0, "night": 1, "days": 14, "food": None}),
        ],
    },
]  # fmt: skip

PRINTED = ["arial.ttf"]
HANDWRITTEN = ["Inkfree.ttf", "segoepr.ttf", "LHANDW.TTF"]


def render(p: dict, rng: random.Random) -> Image.Image:
    fonts = PRINTED if p["style"] == "printed" else HANDWRITTEN
    font_file = FONT_DIR / fonts[rng.randrange(len(fonts))]
    body = ImageFont.truetype(str(font_file), 30)
    head = ImageFont.truetype(str(FONT_DIR / "arial.ttf"), 34)
    img = Image.new("RGB", (1100, 300 + 90 * len(p["lines"])), (250, 248, 240))
    d = ImageDraw.Draw(img)
    d.text(
        (40, 30), "Dr. A. Sharma, MBBS, MD  |  Sunrise Clinic, Pune", font=head, fill=(20, 40, 110)
    )
    d.line((40, 85, 1060, 85), fill=(20, 40, 110), width=3)
    d.text(
        (40, 105), "Name: ____________   Age: 34   Date: 12/12/2026", font=body, fill=(30, 30, 30)
    )
    d.text(
        (40, 165), "Rx", font=ImageFont.truetype(str(FONT_DIR / "arial.ttf"), 48), fill=(0, 0, 0)
    )
    y = 235
    ink = (20, 30, 90) if p["style"] == "handwritten" else (10, 10, 10)
    for i, (line, _) in enumerate(p["lines"], 1):
        x = 70 + (rng.randint(-6, 10) if p["style"] == "handwritten" else 0)
        d.text((x, y), f"{i}. {line}", font=body, fill=ink)
        y += 90
    img = img.rotate(rng.uniform(-2.5, 2.5), expand=True, fillcolor=(235, 235, 230))
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.0)))
    noise = Image.effect_noise(img.size, 18).convert("RGB")
    return Image.blend(img, noise, 0.06)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    rng = random.Random(7)
    truth = {}
    for p in PRESCRIPTIONS:
        render(p, rng).save(OUT / f"{p['id']}.jpg", quality=85)
        truth[p["id"]] = {"style": p["style"], "medicines": [t for _, t in p["lines"]]}
    (OUT / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"Wrote {len(truth)} prescriptions to {OUT}")


if __name__ == "__main__":
    main()
