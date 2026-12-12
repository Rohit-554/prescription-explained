import io

from langchain_core.runnables import RunnableLambda
from PIL import Image

from prescription_explained.config import load_settings
from prescription_explained.models import FieldConfidence, MedicineRecord, Prescription
from prescription_explained.reader import PrescriptionReader, build_reader, prepare_image


def png(w=3000, h=1500) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_images_are_shrunk_and_hashed():
    b64, digest = prepare_image(png())
    img = Image.open(io.BytesIO(__import__("base64").b64decode(b64)))
    assert max(img.size) == 1600
    assert len(digest) == 64


def test_reading_is_cached_by_image(tmp_path):
    calls = []
    sure = FieldConfidence(name=1, dose=1, timing=1, duration=1)
    answer = Prescription(
        is_prescription=True,
        medicines=[MedicineRecord(name_as_written="Tab Dolo 650", morning=1, confidence=sure)],
    )
    model = RunnableLambda(lambda msgs: calls.append(msgs) or answer)
    reader = PrescriptionReader(model, tmp_path / "cache.db")
    assert reader.read(png()).medicines[0].name_as_written == "Tab Dolo 650"
    assert reader.read(png()) == answer
    assert len(calls) == 1


def test_backup_is_a_second_gemini_model():
    reader = build_reader(load_settings({"GOOGLE_API_KEY": "k"}))
    models = [reader.runnable, *reader.fallbacks]
    names = [m.first.model for m in models]
    assert names == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
