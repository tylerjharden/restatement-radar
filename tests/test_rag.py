from restatement_radar.rag_baseline import (
    RERANKER_MODEL,
    OverlapReranker,
    chunk_text,
    provenance,
    retrieve,
)
from restatement_radar.rag_baseline import FastembedReranker

FILING = """ITEM 1. BUSINESS
The company sells widgets.

Note 1. Revenue
Revenue is recognized when control transfers.

Note 2. Inventory
Inventory is stated at the lower of cost or net realizable value.

Footnote 12. Commitments
The lease expires on 2030-06-01.
"""


class Scripted:
    def __init__(self, scores: list[float]):
        self.scores = scores

    def score(self, query: str, documents: list[str]) -> list[float]:
        assert len(documents) == len(self.scores)
        return self.scores


class FakeEncoder:
    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [float(index) for index, _document in enumerate(documents)]


def test_chunks_follow_footnote_boundaries_and_keep_offsets():
    chunks = chunk_text(FILING, "0000000001-20-000001")
    headings = [chunk.heading for chunk in chunks]
    assert headings[0].startswith("ITEM 1")
    assert any(heading.startswith("Note 2") for heading in headings)
    assert any(heading.startswith("Footnote 12") for heading in headings)
    inventory = next(chunk for chunk in chunks if chunk.heading.startswith("Note 2"))
    revenue = next(chunk for chunk in chunks if chunk.heading.startswith("Note 1"))
    assert "net realizable value" in inventory.text
    assert "control transfers" not in inventory.text
    assert FILING[inventory.start : inventory.end] == inventory.text
    assert "control transfers" in revenue.text
    assert "realizable" not in revenue.text


def test_bm25_ranks_the_inventory_note_first():
    chunks = chunk_text(FILING, "0000000001-20-000001")
    hits = retrieve(chunks, "net realizable value", reranker=OverlapReranker(), rerank_k=3)
    assert hits[0].chunk.heading.startswith("Note 2")
    assert hits[0].bm25 > hits[1].bm25


def test_scripted_reranker_can_reverse_bm25_and_provenance_keeps_both_scores():
    chunks = chunk_text(FILING, "0000000001-20-000001")
    bm25_only = retrieve(chunks, "net realizable value", reranker=OverlapReranker(), bm25_k=4, rerank_k=4)
    reversed_scores = [0.0] * len(bm25_only)
    reversed_scores[-1] = 1.0
    # Retrieve from the original chunks with a reranker that prefers the last BM25 candidate.
    # The overlap reranker is not used here.
    class PreferLast:
        def score(self, query: str, documents: list[str]) -> list[float]:
            scores = [0.0] * len(documents)
            scores[-1] = 5.0
            return scores

    hits = retrieve(chunks, "net realizable value", reranker=PreferLast(), bm25_k=4, rerank_k=2)
    assert hits[0].rerank == 5.0
    record = provenance("net realizable value", hits, "scripted")
    assert record["hits"][0]["bm25"] <= record["hits"][1]["bm25"] or hits[0].chunk.heading != bm25_only[0].chunk.heading
    assert {hit["accession"] for hit in record["hits"]} == {"0000000001-20-000001"}
    assert record["hits"][0]["text_sha256"]


def test_fastembed_wrapper_uses_the_injected_encoder_and_the_locked_model_name():
    assert RERANKER_MODEL == "BAAI/bge-reranker-base"
    reranker = FastembedReranker(encoder=FakeEncoder())
    scores = reranker.score("query", ["a", "bb"])
    assert scores == [0.0, 1.0]


def test_query_does_not_need_oracle_line_items_to_return_the_note():
    chunks = chunk_text(FILING, "0000000001-20-000001")
    hits = retrieve(chunks, "What later restatement is already visible in these filings?", reranker=OverlapReranker())
    assert hits
    assert all("FY2019" not in hit.chunk.heading for hit in hits)
