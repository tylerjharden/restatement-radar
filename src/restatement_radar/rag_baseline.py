"""Section and footnote retrieval with BM25 and a cross-encoder rerank."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Protocol, Sequence

from fastembed.rerank.cross_encoder import TextCrossEncoder

RERANKER_MODEL = "BAAI/bge-reranker-base"
_BOUNDARY = re.compile(
    r"(?im)^[ \t]*(?:item\s+\d+[a-z]?|note\s+\d+[a-z]?|footnote\s+\d+[a-z]?)\b[^\n]*"
)
_TOKEN = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Chunk:
    accession: str
    heading: str
    text: str
    start: int
    end: int

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    bm25: float
    rerank: float


class Reranker(Protocol):
    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        pass


class FastembedReranker:
    def __init__(self, model_name: str = RERANKER_MODEL, encoder: object | None = None):
        self.model_name = model_name
        self._encoder = encoder

    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        if not documents:
            return []
        encoder = self._encoder
        if encoder is None:
            encoder = TextCrossEncoder(model_name=self.model_name, lazy_load=True)
            self._encoder = encoder
        return [float(value) for value in encoder.rerank(query, list(documents))]


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.casefold())


def overlap_scores(query: str, documents: Sequence[str]) -> list[float]:
    query_terms = set(tokenize(query))
    return [float(len(query_terms & set(tokenize(document)))) for document in documents]


def chunk_text(text: str, accession: str) -> tuple[Chunk, ...]:
    matches = list(_BOUNDARY.finditer(text))
    if not matches:
        body = text.strip("\n")
        if body == "":
            return ()
        return (Chunk(accession, "document", text, 0, len(text)),)
    spans: list[tuple[int, int, str]] = []
    if matches[0].start() > 0:
        spans.append((0, matches[0].start(), "preamble"))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        heading = match.group(0).strip()
        spans.append((match.start(), end, heading))
    chunks: list[Chunk] = []
    for start, end, heading in spans:
        piece = text[start:end]
        if piece.strip() == "":
            continue
        chunks.append(Chunk(accession, heading, piece, start, end))
    return tuple(chunks)


def _idf(df: int, n_docs: int) -> float:
    return math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))


def bm25_scores(query: str, documents: Sequence[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    docs = [tokenize(document) for document in documents]
    n_docs = len(docs)
    if n_docs == 0:
        return []
    query_terms = tokenize(query)
    if not query_terms:
        return [0.0] * n_docs
    df: dict[str, int] = {}
    for tokens in docs:
        for term in set(tokens):
            df[term] = df.get(term, 0) + 1
    lengths = [len(tokens) for tokens in docs]
    avgdl = sum(lengths) / n_docs or 1.0
    scores: list[float] = []
    for tokens, length in zip(docs, lengths):
        counts: dict[str, int] = {}
        for term in tokens:
            counts[term] = counts.get(term, 0) + 1
        score = 0.0
        for term in query_terms:
            freq = counts.get(term, 0)
            if freq == 0:
                continue
            denom = freq + k1 * (1.0 - b + b * length / avgdl)
            score += _idf(df.get(term, 0), n_docs) * (freq * (k1 + 1.0)) / denom
        scores.append(score)
    return scores


def retrieve(
    chunks: Sequence[Chunk],
    query: str,
    reranker: Reranker | None = None,
    bm25_k: int = 20,
    rerank_k: int = 5,
) -> tuple[Hit, ...]:
    if not chunks:
        return ()
    bm25 = bm25_scores(query, [chunk.text for chunk in chunks])
    order = sorted(range(len(chunks)), key=lambda index: (-bm25[index], index))
    candidates = order[: max(bm25_k, 0)]
    if reranker is None:
        rerank = [0.0] * len(candidates)
    else:
        rerank = list(reranker.score(query, [chunks[index].text for index in candidates]))
        if len(rerank) != len(candidates):
            raise ValueError("reranker returned a different number of scores")
    ranked = sorted(
        range(len(candidates)),
        key=lambda index: (-rerank[index], -bm25[candidates[index]], candidates[index]),
    )
    hits: list[Hit] = []
    for index in ranked[: max(rerank_k, 0)]:
        chunk_index = candidates[index]
        hits.append(Hit(chunks[chunk_index], bm25[chunk_index], rerank[index]))
    return tuple(hits)


def provenance(query: str, hits: Sequence[Hit], reranker_name: str) -> dict:
    return {
        "query": query,
        "reranker": reranker_name,
        "hits": [
            {
                "accession": hit.chunk.accession,
                "heading": hit.chunk.heading,
                "start": hit.chunk.start,
                "end": hit.chunk.end,
                "bm25": hit.bm25,
                "rerank": hit.rerank,
                "text_sha256": hit.chunk.sha256,
            }
            for hit in hits
        ],
    }


class OverlapReranker:
    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        return overlap_scores(query, documents)
