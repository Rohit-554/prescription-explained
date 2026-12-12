import base64
import io
import sqlite3
from pathlib import Path

import pytest
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from PIL import Image

from prescription_explained.config import load_settings
from prescription_explained.data.build import SCHEMA, load_products
from prescription_explained.explain import Writer
from prescription_explained.graph import Deps, build_graph
from prescription_explained.matching import Matcher
from prescription_explained.models import Explanation, FieldConfidence, MedicineRecord, Prescription
from prescription_explained.reader import PrescriptionReader
from prescription_explained.safety import QuestionScope, Verdicts
from prescription_explained.sources import LabelClient

FIXTURES = Path(__file__).parent / "fixtures"


def record(name, conf=1.0, **kw):
    c = FieldConfidence(name=1, dose=1, timing=conf, duration=1)
    return MedicineRecord(name_as_written=name, confidence=c, **kw)


READING = Prescription(
    is_prescription=True,
    medicines=[
        record("Tab Dolo 650", morning=1, night=1, duration_days=5, food="after"),
        record("Tab Pan 40", conf=0.4, morning=1, duration_days=5),
        record("Tab Xyzzol 50", morning=1),
    ],
)


def make_deps(tmp_path, reading):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    load_products(conn, FIXTURES / "matching.csv")
    explained = RunnableLambda(lambda m: Explanation(claims=[]))
    deps = Deps(
        settings=load_settings({}),
        conn=conn,
        matcher=Matcher(conn),
        reader=PrescriptionReader(RunnableLambda(lambda m: reading), tmp_path / "c.db"),
        labels=LabelClient(tmp_path / "c.db", fetch=lambda q: []),
        writer=Writer(
            explained,
            RunnableLambda(lambda m: Verdicts(supported=[])),
            RunnableLambda(lambda m: QuestionScope(scope="other")),
        ),
        config={},
    )
    return deps


def make_graph(tmp_path, reading):
    return build_graph(make_deps(tmp_path, reading), InMemorySaver())


@pytest.fixture
def graph(tmp_path):
    return make_graph(tmp_path, READING)


def image_b64():
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def test_pauses_for_confirmation_then_finishes(graph):
    cfg = {"configurable": {"thread_id": "t1"}}
    paused = graph.invoke({"image_b64": image_b64(), "language": "en"}, cfg)
    lines = paused["__interrupt__"][0].value["lines"]
    assert [ln["chosen"]["name"] if ln["chosen"] else None for ln in lines][:2] == [
        "Dolo 650 Tablet",
        "PAN 40 Tablet",
    ]
    assert lines[0]["check"] == []
    assert "timing" in lines[1]["check"]  # read with low confidence
    assert "medicine" in lines[2]["check"]  # not a known medicine

    edits = {
        "lines": [
            {"index": 0},
            {"index": 1, "record": {"morning": 1, "night": 1}},  # user fixes the timing
            {"index": 2, "remove": True},
            {"index": None, "name": "Paracetamol 500", "record": {"night": 1, "duration_days": 2}},
        ]
    }
    done = graph.invoke(Command(resume=edits), cfg)
    names = [ln["chosen"]["name"] for ln in done["lines"]]
    assert names == ["Dolo 650 Tablet", "PAN 40 Tablet", "Paracetamol 500mg (generic)"]
    assert done["lines"][1]["record"]["night"] == 1
    # Dolo and the added paracetamol share an ingredient.
    assert any(w["kind"] == "duplicate" and "paracetamol" in w["text"] for w in done["warnings"])
    assert [(s["medicine"], s["slot"]) for s in done["schedule"]] == [
        ("Dolo 650 Tablet", "morning"),
        ("PAN 40 Tablet", "morning"),
        ("Dolo 650 Tablet", "night"),
        ("PAN 40 Tablet", "night"),
        ("Paracetamol 500mg (generic)", "night"),
    ]
    assert "rx:0" in done["sources"] and "product:1" in done["sources"]
    assert done["image_b64"] == ""  # the photo is not kept


def test_not_a_prescription_ends_without_pausing(tmp_path):
    graph = make_graph(tmp_path, Prescription(is_prescription=False))
    out = graph.invoke({"image_b64": image_b64()}, {"configurable": {"thread_id": "t2"}})
    assert out["is_prescription"] is False
    assert "__interrupt__" not in out
    assert "schedule" not in out
