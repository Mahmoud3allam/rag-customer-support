"""Chunking tests: pure functions over in-memory Documents."""

import pytest
from langchain_core.documents import Document

from app.ingestion.chunking import split_documents

MARKDOWN = """# Refund Policy

Intro line.

## Return window

You can return items within 30 days.

## Exceptions

Gift cards cannot be returned.
"""


def markdown_doc() -> Document:
    return Document(page_content=MARKDOWN, metadata={"source": "refund.md", "format": "markdown"})


def test_markdown_is_split_at_headings_with_section_path() -> None:
    chunks = split_documents([markdown_doc()], chunk_size=500, chunk_overlap=50)

    assert [c.metadata["section"] for c in chunks] == [
        "Refund Policy",
        "Refund Policy > Return window",
        "Refund Policy > Exceptions",
    ]
    # The heading path is prefixed to the text, so each chunk carries its context.
    assert chunks[2].page_content == "Refund Policy > Exceptions\n\nGift cards cannot be returned."


def test_chunk_index_counts_up_per_source() -> None:
    other = Document(page_content="Plain text.", metadata={"source": "notes.txt", "format": "text"})

    chunks = split_documents([markdown_doc(), other], chunk_size=500, chunk_overlap=50)

    assert [(c.metadata["source"], c.metadata["chunk_index"]) for c in chunks] == [
        ("refund.md", 0), ("refund.md", 1), ("refund.md", 2), ("notes.txt", 0),
    ]


def test_long_text_is_cut_to_size_with_overlap() -> None:
    sentences = " ".join(f"Sentence number {i} is here." for i in range(40))
    document = Document(page_content=sentences, metadata={"source": "long.txt", "format": "text"})

    chunks = split_documents([document], chunk_size=200, chunk_overlap=50)

    assert len(chunks) > 1
    assert all(len(c.page_content) <= 200 for c in chunks)
    # Overlap: the start of each chunk repeats text from the end of the previous one.
    assert chunks[1].page_content.split()[0] in chunks[0].page_content


def test_headings_can_be_ignored_for_comparison() -> None:
    chunks = split_documents([markdown_doc()], chunk_size=500, chunk_overlap=50,
                             respect_headings=False)

    assert len(chunks) == 1
    assert "section" not in chunks[0].metadata


def test_overlap_must_be_smaller_than_size() -> None:
    with pytest.raises(ValueError):
        split_documents([markdown_doc()], chunk_size=100, chunk_overlap=100)
