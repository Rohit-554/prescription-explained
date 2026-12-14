import io

from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from PIL import Image

from prescription_explained import app as web
from prescription_explained.graph import build_graph

from .test_graph import READING, make_deps


def client(tmp_path, reading=READING):
    deps = make_deps(tmp_path, reading)
    web.APP.update(deps=deps, graph=build_graph(deps, InMemorySaver()))
    return TestClient(web.app)  # no lifespan: the fakes above stand in for real models


def photo():
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, format="JPEG")
    return {"image": ("rx.jpg", buf.getvalue(), "image/jpeg")}


def test_page_is_served(tmp_path):
    r = client(tmp_path).get("/")
    assert r.status_code == 200 and "Prescription Explained" in r.text


def test_full_flow(tmp_path):
    c = client(tmp_path)
    started = c.post("/api/runs", files=photo(), data={"language": "en"}).json()
    assert started["status"] == "confirm"
    assert len(started["lines"]) == 3
    run = started["id"]

    edits = {"lines": [{"index": 0}, {"index": 1}, {"index": 2, "remove": True}]}
    done = c.post(f"/api/runs/{run}/confirm", json=edits).json()
    assert done["status"] == "done"
    assert [ln["chosen"]["name"] for ln in done["lines"]] == ["Dolo 650 Tablet", "PAN 40 Tablet"]
    assert c.get(f"/api/runs/{run}").json()["schedule"] == done["schedule"]

    ics = c.get(f"/api/runs/{run}/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    assert ics.text.count("BEGIN:VEVENT") == len(done["schedule"])

    answer = c.post(f"/api/runs/{run}/ask", json={"question": "What is this for?"}).json()
    assert answer["claims"] == [] and answer["refusal"]  # the fake scope model says "other"

    chat = {"question": "And with food?", "line": 0, "history": [{"role": "user", "text": "Hi"}]}
    assert c.post(f"/api/runs/{run}/ask", json=chat).status_code == 200
    assert c.post(f"/api/runs/{run}/ask", json={**chat, "line": 5}).status_code == 400
    assert (
        c.post(f"/api/runs/{run}/ask", json={**chat, "language": "hi"})
        .json()["refusal"]
        .startswith("मैं")
    )
    assert c.post(f"/api/runs/{run}/ask", json={**chat, "language": "fr"}).status_code == 422


def test_not_a_prescription(tmp_path):
    from prescription_explained.models import Prescription

    c = client(tmp_path, Prescription(is_prescription=False))
    assert c.post("/api/runs", files=photo()).json()["status"] == "not_prescription"


def test_unknown_run_and_bad_language(tmp_path):
    c = client(tmp_path)
    assert c.get("/api/runs/nope").status_code == 404
    assert c.post("/api/runs", files=photo(), data={"language": "fr"}).status_code == 400


def test_search(tmp_path):
    hits = client(tmp_path).get("/api/search", params={"q": "dolo 650"}).json()
    assert hits[0]["name"] == "Dolo 650 Tablet"
