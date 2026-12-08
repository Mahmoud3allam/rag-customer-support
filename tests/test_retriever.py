"""Retriever data tests (no network)."""

from app.retrieval.retriever import RetrievedChunk


def make_chunk(**overrides: object) -> RetrievedChunk:
    values = dict(content="text", source="refund-policy.md", section=None, chunk_index=0,
                  page=None, distance=0.2, vector_rank=1, relevance=0.9)
    values.update(overrides)
    return RetrievedChunk(**values)  # type: ignore[arg-type]


def test_citation_label_uses_last_heading() -> None:
    chunk = make_chunk(section="Refund and Return Policy > Refund timing")
    assert chunk.citation_label == "refund-policy.md › Refund timing"


def test_citation_label_includes_pdf_page() -> None:
    chunk = make_chunk(source="manual.pdf", page=3)
    assert chunk.citation_label == "manual.pdf, p. 3"
