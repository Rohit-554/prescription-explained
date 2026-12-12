"""The prescription pipeline as a LangGraph graph.

read -> match -> confirm (pauses for the user) -> facts -> safety -> generics -> schedule
-> explain. State holds plain JSON so runs can be checkpointed in SQLite and resumed later.
"""

import base64
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from loguru import logger

from prescription_explained.alternatives import cheaper_options, jan_aushadhi
from prescription_explained.config import Settings
from prescription_explained.data.composition import moiety
from prescription_explained.data.store import PRODUCT_COLUMNS, product_from_row
from prescription_explained.explain import Writer, rx_source
from prescription_explained.matching import Matcher
from prescription_explained.models import Line, MedicineRecord, Prescription, Product, Salt, Source
from prescription_explained.reader import PrescriptionReader
from prescription_explained.safety import duplicate_warnings, interaction_warnings, product_source
from prescription_explained.schedule import build_schedule
from prescription_explained.sources import LabelClient, dataset_source

EXPLAIN_RETRY_SECONDS = 5.0


class State(TypedDict, total=False):
    image_b64: str
    language: str
    is_prescription: bool
    lines: list[dict]
    sources: dict[str, dict]
    line_sources: list[list[str]]
    warnings: list[dict]
    alternatives: list[list[dict]]
    jan_aushadhi: list[dict | None]
    schedule: list[dict]
    as_needed: list[str]
    explanations: list[list[dict]]


@dataclass
class Deps:
    settings: Settings
    conn: sqlite3.Connection
    matcher: Matcher
    reader: PrescriptionReader
    labels: LabelClient
    writer: Writer
    config: dict


def _lines(state: State) -> list[Line]:
    return [Line.model_validate(d) for d in state.get("lines", [])]


def _dump(items) -> list[dict]:
    return [i.model_dump(mode="json") for i in items]


def find_product(conn: sqlite3.Connection, product_id: str) -> Product | None:
    if product_id.startswith("generic:"):
        _, salt, strength = product_id.split(":", 2)
        strength = None if strength == "?" else strength
        return Product(
            id=product_id,
            name=f"{salt.title()} {strength or ''}".strip() + " (generic)",
            salts=[Salt(name=salt, strength=strength)],
        )
    row = conn.execute(f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = ?", (product_id,))
    hit = row.fetchone()
    return product_from_row(hit) if hit else None


def build_graph(deps: Deps, checkpointer=None):
    threshold = deps.settings.confidence_threshold

    def match_line(record: MedicineRecord) -> Line:
        result = deps.matcher.match(record.name_as_written)
        line = Line(
            record=record,
            candidates=[c.product for c in result.candidates],
            chosen=result.best.product if result.best else None,
            match_confidence=result.confidence,
        )
        line.check = record.uncertain_fields(threshold)
        if result.confidence < threshold:
            line.check.append("medicine")
        return line

    def read(state: State) -> State:
        rx: Prescription = deps.reader.read(
            base64.b64decode(state["image_b64"]), config=deps.config
        )
        return {
            "is_prescription": rx.is_prescription,
            "lines": _dump(Line(record=m) for m in rx.medicines),
            "image_b64": "",  # not kept once read
        }

    def match(state: State) -> State:
        return {"lines": _dump(match_line(ln.record) for ln in _lines(state))}

    def confirm(state: State) -> State:
        """Pauses until the user has checked the reading against the paper."""
        edits = interrupt({"lines": state["lines"]})
        lines = _lines(state)
        out = []
        for edit in edits.get("lines", []):
            index = edit.get("index")
            if edit.get("remove"):
                continue
            if index is None:  # a medicine the reader missed
                fields = {"name_as_written": edit["name"], **edit.get("record", {})}
                fields["confidence"] = {"name": 1, "dose": 1, "timing": 1, "duration": 1}
                line = match_line(MedicineRecord.model_validate(fields))
            else:
                line = lines[index]
                record = line.record.model_copy(update=edit.get("record", {}))
                line = line.model_copy(update={"record": record})
            if edit.get("product_id"):
                product = find_product(deps.conn, edit["product_id"])
                if product:
                    line = line.model_copy(update={"chosen": product, "match_confidence": 1.0})
            elif edit.get("salt_text"):
                best = deps.matcher.match(edit["salt_text"]).best
                line = line.model_copy(
                    update={"chosen": best.product if best else None, "match_confidence": 1.0}
                )
            out.append(line.model_copy(update={"check": []}))
        return {"lines": _dump(out)}

    def facts(state: State) -> State:
        lines = _lines(state)
        sources: dict[str, Source] = {}
        per_line: list[list[str]] = []
        salts = {moiety(s.name) for ln in lines if ln.chosen for s in ln.chosen.salts}
        with ThreadPoolExecutor(4) as pool:
            labels = dict(zip(salts, pool.map(deps.labels.sources, salts), strict=True))
        for i, ln in enumerate(lines):
            ids = []
            rx = rx_source(i, ln)
            sources[rx.id] = rx
            ids.append(rx.id)
            if ln.chosen:
                for src in [dataset_source(deps.conn, ln.chosen.salts), product_source(ln)]:
                    if src:
                        sources[src.id] = src
                        ids.append(src.id)
                for salt in sorted({moiety(s.name) for s in ln.chosen.salts}):
                    for src in labels.get(salt, []):
                        sources[src.id] = src
                        ids.append(src.id)
            per_line.append(ids)
        return {"sources": {k: v.model_dump(mode="json") for k, v in sources.items()},
                "line_sources": per_line}  # fmt: skip

    def safety(state: State) -> State:
        lines = _lines(state)
        sources = {k: Source.model_validate(v) for k, v in state["sources"].items()}
        warnings = duplicate_warnings(lines) + interaction_warnings(lines, sources)
        return {"warnings": _dump(warnings)}

    def generics(state: State) -> State:
        alts, ja = [], []
        for ln in _lines(state):
            if ln.chosen:
                alts.append(_dump(cheaper_options(deps.conn, ln.chosen, ln.record)))
                item = jan_aushadhi(deps.conn, ln.chosen)
                ja.append(item.model_dump() if item else None)
            else:
                alts.append([])
                ja.append(None)
        return {"alternatives": alts, "jan_aushadhi": ja}

    def schedule(state: State) -> State:
        items, as_needed = build_schedule(
            [(ln.label, ln.record) for ln in _lines(state)], deps.settings
        )
        return {"schedule": _dump(items), "as_needed": as_needed}

    def explain(state: State) -> State:
        lines = _lines(state)
        sources = {k: Source.model_validate(v) for k, v in state["sources"].items()}
        language = state.get("language", "en")

        def one(i: int) -> list[dict]:
            if not lines[i].chosen:
                return []
            own = [sources[s] for s in state["line_sources"][i]]
            for attempt in range(2):
                try:
                    return _dump(deps.writer.explain(lines[i], own, language))
                except Exception as e:  # one failed explanation should not sink the others
                    logger.warning(f"Explanation failed for {lines[i].label}: {type(e).__name__}")
                    if attempt == 0:
                        time.sleep(EXPLAIN_RETRY_SECONDS)
            return []

        # Two at a time keeps free-tier model quotas from failing a whole prescription.
        with ThreadPoolExecutor(2) as pool:
            return {"explanations": list(pool.map(one, range(len(lines))))}

    def after_read(state: State) -> str:
        return "match" if state.get("is_prescription") and state.get("lines") else END

    g = StateGraph(State)
    for name, fn in [("read", read), ("match", match), ("confirm", confirm), ("facts", facts),
                     ("safety", safety), ("generics", generics), ("schedule", schedule),
                     ("explain", explain)]:  # fmt: skip
        g.add_node(name, fn)
    g.add_edge(START, "read")
    g.add_conditional_edges("read", after_read, ["match", END])
    for a, b in [("match", "confirm"), ("confirm", "facts"), ("facts", "safety"),
                 ("safety", "generics"), ("generics", "schedule"), ("schedule", "explain"),
                 ("explain", END)]:  # fmt: skip
        g.add_edge(a, b)
    return g.compile(checkpointer=checkpointer)


def sqlite_checkpointer(path: Path) -> SqliteSaver:
    path.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(path, check_same_thread=False))


def run_config(thread_id: str, deps: Deps) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}, **deps.config}


def create_deps(settings: Settings) -> Deps:
    """Real models, database and caches, as used by the app."""
    from prescription_explained.data.store import connect
    from prescription_explained.explain import build_writer
    from prescription_explained.llm import tracing_callbacks
    from prescription_explained.reader import build_reader

    config = {"callbacks": tracing_callbacks(settings)}
    conn = connect(settings.db_path)
    cache = settings.db_path.parent / "cache.db"
    return Deps(
        settings=settings,
        conn=conn,
        matcher=Matcher(conn),
        reader=PrescriptionReader(build_reader(settings), cache),
        labels=LabelClient(cache),
        writer=build_writer(settings, config),
        config=config,
    )
