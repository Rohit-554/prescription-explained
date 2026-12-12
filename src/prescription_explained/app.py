"""The web app: upload a photo, check the reading, then see results and ask questions.

Run with `uv run prescription-explained` and open http://127.0.0.1:8000.
"""

import base64
import uuid
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from langgraph.types import Command
from loguru import logger
from pydantic import BaseModel

from prescription_explained.config import load_settings
from prescription_explained.graph import build_graph, create_deps, run_config, sqlite_checkpointer
from prescription_explained.models import Line, ScheduleItem, Source
from prescription_explained.schedule import to_ics

STATIC = Path(__file__).with_name("static")
MAX_UPLOAD = 10 * 1024 * 1024
APP: dict = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = load_settings()
    deps = create_deps(settings)
    APP["deps"] = deps
    APP["graph"] = build_graph(deps, sqlite_checkpointer(settings.db_path.parent / "runs.db"))
    logger.info("Ready at http://127.0.0.1:8000")
    yield


app = FastAPI(title="Prescription Explained", lifespan=lifespan)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


def _values(run_id: str) -> dict:
    snapshot = APP["graph"].get_state(run_config(run_id, APP["deps"]))
    if not snapshot.values:
        raise HTTPException(404, "Run not found")
    return snapshot.values


def _paused(run_id: str, out: dict) -> dict:
    if out.get("is_prescription") is False or not out.get("lines"):
        return {"id": run_id, "status": "not_prescription"}
    return {"id": run_id, "status": "confirm", "lines": out["__interrupt__"][0].value["lines"]}


@app.post("/api/runs")
def start_run(
    image: Annotated[UploadFile, File()], language: Annotated[str, Form()] = "en"
) -> dict:
    if language not in ("en", "hi"):
        raise HTTPException(400, "language must be en or hi")
    data = image.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Photo is larger than 10 MB")
    run_id = uuid.uuid4().hex
    try:
        out = APP["graph"].invoke(
            {"image_b64": base64.b64encode(data).decode(), "language": language},
            run_config(run_id, APP["deps"]),
        )
    except Exception as e:
        logger.exception("Reading failed")
        raise HTTPException(502, "Could not read the photo right now. Please try again.") from e
    return _paused(run_id, out)


class Confirmation(BaseModel):
    lines: list[dict]


@app.post("/api/runs/{run_id}/confirm")
def confirm(run_id: str, body: Confirmation) -> dict:
    _values(run_id)
    try:
        out = APP["graph"].invoke(
            Command(resume=body.model_dump()), run_config(run_id, APP["deps"])
        )
    except Exception as e:
        logger.exception("Pipeline failed")
        raise HTTPException(502, "Something went wrong. Please try again.") from e
    return result(run_id, out)


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    return result(run_id, _values(run_id))


def result(run_id: str, v: dict) -> dict:
    return {
        "id": run_id,
        "status": "done",
        "language": v.get("language", "en"),
        "lines": v.get("lines", []),
        "warnings": v.get("warnings", []),
        "explanations": v.get("explanations", []),
        "alternatives": v.get("alternatives", []),
        "jan_aushadhi": v.get("jan_aushadhi", []),
        "schedule": v.get("schedule", []),
        "as_needed": v.get("as_needed", []),
        "sources": v.get("sources", {}),
    }


@app.get("/api/runs/{run_id}/calendar.ics")
def calendar(run_id: str) -> Response:
    items = [ScheduleItem.model_validate(i) for i in _values(run_id).get("schedule", [])]
    return Response(
        to_ics(items, date.today()),
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="medicine-schedule.ics"'},
    )


class Question(BaseModel):
    question: str


@app.post("/api/runs/{run_id}/ask")
def ask(run_id: str, body: Question) -> dict:
    v = _values(run_id)
    question = body.question.strip()[:500]
    if not question:
        raise HTTPException(400, "Ask a question")
    lines = [Line.model_validate(d) for d in v.get("lines", [])]
    sources = [Source.model_validate(s) for s in v.get("sources", {}).values()]
    try:
        claims, refusal = APP["deps"].writer.answer(
            question, lines, sources, v.get("language", "en")
        )
    except Exception as e:
        logger.exception("Answer failed")
        raise HTTPException(502, "Could not answer right now. Please try again.") from e
    by_id = {s.id: s for s in sources}
    return {
        "claims": [c.model_dump() for c in claims],
        "refusal": refusal,
        "sources": {c.source_id: by_id[c.source_id].model_dump() for c in claims},
    }


@app.get("/api/search")
def search(q: str) -> list[dict]:
    """Candidates for correcting a medicine by hand."""
    result_ = APP["deps"].matcher.match(q[:100], k=8)
    return [
        {
            "id": c.product.id,
            "name": c.product.name,
            "salts": [s.model_dump() for s in c.product.salts],
            "price": c.product.price,
            "pack": c.product.pack,
        }
        for c in result_.candidates
    ]


def main() -> None:
    import uvicorn

    uvicorn.run("prescription_explained.app:app", host="127.0.0.1", port=8000)
