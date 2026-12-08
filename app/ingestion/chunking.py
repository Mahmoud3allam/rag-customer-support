"""Chunking: cut whole documents into small, searchable pieces.

Why chunk at all? An embedding is ONE vector for a whole text. Embed a 10-page manual as
one vector and its meaning gets "averaged out": a question about resetting the earbuds
matches it only weakly. Small chunks each carry one focused idea, so search finds the
exact passage, and Claude reads only what's relevant (cheaper, more accurate).

Two steps:
1. Structure-aware split (Markdown/HTML): cut at headings first, so a chunk never mixes
   "Refund timing" with "Exchanges". The heading path is kept as `section` metadata.
2. Size split: `RecursiveCharacterTextSplitter` cuts anything still too long, trying the
   gentlest boundary first: paragraph ("\n\n"), then line, then sentence, then word.
"""

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE

# Formats whose text has Markdown headings (HTML headings are converted by the loader).
_HEADED_FORMATS = {"markdown", "html"}
_HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3")]


def split_documents(
    documents: list[Document],
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    respect_headings: bool = True,
) -> list[Document]:
    """Split documents into chunks. Each chunk keeps its document's metadata, plus:

    - `section`: heading path, e.g. "Refund and Return Policy > Refund timing" (if any)
    - `chunk_index`: 0, 1, 2... position within its source document

    `respect_headings=False` skips step 1 (size-only splitting), for comparison.
    """
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size")

    size_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],  # gentlest boundary first
    )

    chunks: list[Document] = []
    counters: dict[str, int] = {}  # source -> next chunk_index (PDF pages counted together)
    for document in documents:
        sections = _split_by_headings(document) if respect_headings else [document]
        for section in sections:
            for piece in size_splitter.split_documents([section]):
                source = piece.metadata["source"]
                piece.metadata["chunk_index"] = counters.get(source, 0)
                counters[source] = piece.metadata["chunk_index"] + 1
                piece.page_content = _with_heading(piece)
                chunks.append(piece)
    return chunks


def _split_by_headings(document: Document) -> list[Document]:
    """Cut a Markdown/HTML document at its headings; other formats pass through whole."""
    if document.metadata.get("format") not in _HEADED_FORMATS:
        return [document]
    splitter = MarkdownHeaderTextSplitter(headers_to_split_on=_HEADERS, strip_headers=True)
    sections = []
    for section in splitter.split_text(document.page_content):
        # The splitter returns {"h1": "...", "h2": "..."}; join them into one path.
        path = " > ".join(section.metadata[level] for _, level in _HEADERS
                          if level in section.metadata)
        metadata = {**document.metadata}
        if path:
            metadata["section"] = path
        sections.append(Document(page_content=section.page_content, metadata=metadata))
    return sections


def _with_heading(chunk: Document) -> str:
    """Prefix the chunk with where it came from.

    "Exceptions are gift cards..." alone is ambiguous; prefixed with
    "Refund and Return Policy > Items that cannot be returned" it embeds (and reads, for
    Claude) with its context. This trick is often called a contextual chunk header.
    """
    section = chunk.metadata.get("section")
    return f"{section}\n\n{chunk.page_content}" if section else chunk.page_content
