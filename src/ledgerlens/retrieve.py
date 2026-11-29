"""Hybrid retrieval: BM25 keyword search fused with dense embeddings by reciprocal rank fusion.

BM25 alone runs everywhere (tests, CI, offline mode). When the LLM backend can embed text, dense
similarity is added, which helps with paraphrased questions ("why did sales climb?").
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence

from rank_bm25 import BM25Okapi

from .ingest import Chunk, Document

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = set(
    "the a an of and or to in on for by with was were is are be been as at from that this which "
    "what how why did does do it its their there than then into over".split()
)


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if len(t) > 1 and t not in _STOP]


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


class Retriever:
    def __init__(self, doc: Document, embed: Callable[[list[str]], list[list[float]] | None] | None = None):
        self.doc = doc
        self.chunks = doc.chunks
        self._bm25 = BM25Okapi([tokenize(c.text) for c in self.chunks]) if self.chunks else None
        self._embed = embed
        self._vectors: list[list[float]] | None = None

    def _dense(self) -> list[list[float]] | None:
        if self._embed and self._vectors is None and self.chunks:
            try:
                self._vectors = self._embed([c.text for c in self.chunks])
            except Exception:  # embedding model unavailable (quota, region, retired): keyword search only
                self._embed = None
        return self._vectors

    def search(self, queries: Sequence[str], k: int = 4) -> list[tuple[Chunk, float]]:
        """Return the top ``k`` chunks for one or more queries, best first, with a fused score."""
        if not self.chunks:
            return []
        fused: dict[int, float] = {}
        rrf = 60.0
        vectors = self._dense()
        try:
            qvecs = self._embed(list(queries)) if vectors is not None and self._embed else None
        except Exception:
            qvecs = None
        for qi, q in enumerate(queries):
            if self._bm25 is not None:
                scores = self._bm25.get_scores(tokenize(q))
                for rank, idx in enumerate(sorted(range(len(scores)), key=lambda i: -scores[i])):
                    if scores[idx] > 0:
                        fused[idx] = fused.get(idx, 0.0) + 1.0 / (rrf + rank + 1)
            if qvecs:
                sims = [_cosine(qvecs[qi], v) for v in vectors]
                for rank, idx in enumerate(sorted(range(len(sims)), key=lambda i: -sims[i])):
                    fused[idx] = fused.get(idx, 0.0) + 1.0 / (rrf + rank + 1)
        best = sorted(fused.items(), key=lambda kv: -kv[1])[:k]
        return [(self.chunks[i], round(s, 5)) for i, s in best]
