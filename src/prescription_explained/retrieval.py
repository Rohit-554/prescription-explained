"""Finds the source passages most relevant to a question, in Hindi or English."""

import re
from functools import cache

import numpy as np

from prescription_explained.models import Source

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CHUNK_CHARS = 600


@cache
def _embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(EMBEDDING_MODEL)


def chunks(source: Source) -> list[Source]:
    """Splits a source into passages that keep its id, so citations still point home."""
    sentences = re.split(r"(?<=[.।!?])\s+", source.text)
    out, current = [], ""
    for s in sentences:
        if current and len(current) + len(s) > CHUNK_CHARS:
            out.append(current)
            current = ""
        current = f"{current} {s}".strip()
    if current:
        out.append(current)
    return [source.model_copy(update={"text": c}) for c in out]


def top_passages(question: str, sources: list[Source], k: int = 6, embed=None) -> list[Source]:
    passages = [c for s in sources for c in chunks(s)]
    if not passages:
        return []
    embed = embed or (lambda texts: list(_embedder().embed(texts)))
    vectors = np.array(embed([f"{p.title}. {p.text}" for p in passages] + [question]))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9
    scores = vectors[:-1] @ vectors[-1]
    order = np.argsort(-scores)[:k]
    return merge([passages[i] for i in order])


def merge(passages: list[Source]) -> list[Source]:
    """One source per id, its passages joined, so a citation names exactly one text."""
    by_id: dict[str, Source] = {}
    for p in passages:
        if p.id in by_id:
            by_id[p.id] = by_id[p.id].model_copy(update={"text": f"{by_id[p.id].text} … {p.text}"})
        else:
            by_id[p.id] = p
    return list(by_id.values())
