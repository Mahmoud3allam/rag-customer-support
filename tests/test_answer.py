"""Answer helpers: source formatting and citation extraction (no API calls)."""

from app.agent.answer import extract_citations, format_sources
from app.retrieval.retriever import RetrievedChunk


def chunk(source: str, content: str = "text") -> RetrievedChunk:
    return RetrievedChunk(content=content, source=source, section=None, chunk_index=0,
                          page=None, distance=0.1, vector_rank=1, relevance=0.9)


CHUNKS = [chunk("a.md", "Alpha"), chunk("b.md", "Beta"), chunk("c.md", "Gamma")]


def test_sources_are_numbered_from_one() -> None:
    text = format_sources(CHUNKS[:2])
    assert text == ('<source id="1" title="a.md">\nAlpha\n</source>\n\n'
                    '<source id="2" title="b.md">\nBeta\n</source>')


def test_citations_keep_numbers_in_first_cited_order_without_duplicates() -> None:
    citations = extract_citations("Yes [3]. Also [1], and again [3].", CHUNKS)
    assert [(c.number, c.chunk.source) for c in citations] == [(3, "c.md"), (1, "a.md")]


def test_out_of_range_citations_are_ignored() -> None:
    assert extract_citations("See [0] and [7].", CHUNKS) == []
