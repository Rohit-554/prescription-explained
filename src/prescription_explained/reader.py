"""Reads a prescription photo into structured records with a vision model."""

import base64
import hashlib
import io
import sqlite3
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from loguru import logger
from PIL import Image, ImageOps

from prescription_explained.config import Settings
from prescription_explained.models import Prescription

MAX_SIDE = 1600

INSTRUCTIONS = """You read photos of prescriptions written by Indian doctors.

Return one record for each medicine listed under Rx. Ignore the clinic header, the patient's
details, diagnosis, advice and tests. Never add a medicine that is not written.

name_as_written: copy the medicine exactly as written, keeping the form prefix (Tab, Cap, Syp,
Inj), the strength and any suffix such as D, M, SP, AV, Duo or Forte. Do not correct the
spelling or expand it into a generic name.

Timing. "1-0-1" gives the doses for morning, afternoon and night. Common shorthand:
OD = once a day (morning); BD or BID = morning and night; TDS or TID = morning, afternoon
and night; QID = four times (count morning 1, afternoon 2, night 1); HS = at night;
SOS or PRN = only when needed (set as_needed and leave the timing at 0).

dose: the amount per dose if written, such as "1 tablet", "5 ml" or "1/2 tablet".

food: AF, PC, "after food" or "after meals" = after; BF, BBF, AC, "before food" or
"empty stomach" = before; "with food" = with. Leave it empty if not written.

duration_days: "x 5 days", "5d" or "5/7" = 5; "x 1 week" = 7; "x 1 month" = 30. Leave it
empty for "continue" or when no duration is written.

confidence: for each field give 1.0 when it is clearly legible and correct, about 0.7 when
you had to interpret shorthand, and below 0.6 when you are guessing at the handwriting.
A field that is not written at all counts as read correctly. Being honest here matters
more than being complete: uncertain fields are shown to the patient to check.

If the image is not a prescription, set is_prescription to false and return no medicines."""


def prepare_image(data: bytes) -> tuple[str, str]:
    """Returns a base64 JPEG no larger than MAX_SIDE, and the hash of the original bytes."""
    digest = hashlib.sha256(data).hexdigest()
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return base64.b64encode(buf.getvalue()).decode(), digest


def gemini_chat(spec: str, api_key: str, retries: int = 1):
    """A Gemini chat model; `name@low` sets the thinking level."""
    from langchain_google_genai import ChatGoogleGenerativeAI

    name, _, thinking = spec.partition("@")
    kwargs = {"thinking_level": thinking} if thinking else {}
    return ChatGoogleGenerativeAI(
        model=name, google_api_key=api_key, temperature=0, max_retries=retries, **kwargs
    )


def gemini(spec: str, api_key: str) -> Runnable:
    """A Gemini model that reads into the Prescription schema."""
    return gemini_chat(spec, api_key).with_structured_output(Prescription)


def build_reader(settings: Settings) -> Runnable:
    """The reading model, falling back to a second Gemini model with its own quota."""
    if not settings.google_api_key:
        raise RuntimeError("Set GOOGLE_API_KEY to read prescriptions.")
    primary = gemini(settings.reader_model, settings.google_api_key)
    if settings.backup_reader_model == settings.reader_model:
        return primary
    return primary.with_fallbacks([gemini(settings.backup_reader_model, settings.google_api_key)])


def messages_for(image_b64: str) -> list:
    return [
        SystemMessage(INSTRUCTIONS),
        HumanMessage(
            content=[
                {"type": "text", "text": "Read this prescription."},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}},
            ]
        ),
    ]


class PrescriptionReader:
    """Reads images, caching results by image hash so a retry costs nothing."""

    def __init__(self, model: Runnable, cache_path: Path):
        self.model = model
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache = sqlite3.connect(cache_path, check_same_thread=False)
        self.cache.execute("CREATE TABLE IF NOT EXISTS readings (hash TEXT PRIMARY KEY, body TEXT)")

    def read(self, data: bytes, config: dict | None = None) -> Prescription:
        image_b64, digest = prepare_image(data)
        hit = self.cache.execute("SELECT body FROM readings WHERE hash = ?", (digest,)).fetchone()
        if hit:
            return Prescription.model_validate_json(hit[0])
        result = self.model.invoke(messages_for(image_b64), config=config)
        if not isinstance(result, Prescription):
            result = Prescription.model_validate(result)
        logger.info(f"Read {len(result.medicines)} medicines")
        with self.cache:
            self.cache.execute(
                "INSERT OR REPLACE INTO readings VALUES (?,?)", (digest, result.model_dump_json())
            )
        return result
