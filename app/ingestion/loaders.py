"""Loaders: turn a file on disk into LangChain `Document`s (text + metadata).

A `Document` is LangChain's basic unit: `page_content: str` plus `metadata: dict`.
Swift analogy: `struct Document { var pageContent: String; var metadata: [String: Any] }`.

Every loader returns *whole* documents (one per file, or one per PDF page). Cutting
them into chunks is a separate step (chunking.py), so each step can be tested alone.
"""

from pathlib import Path

from bs4 import BeautifulSoup
from docx import Document as DocxFile
from langchain_core.documents import Document
from pypdf import PdfReader

# Extension -> format name. Also the list of files we know how to read.
SUPPORTED_FORMATS = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".html": "html",
    ".htm": "html",
    ".pdf": "pdf",
    ".docx": "docx",
}

# HTML parts that are page chrome, not content: drop them before extracting text.
_HTML_NOISE_TAGS = ["script", "style", "nav", "header", "footer", "noscript"]
# Elements that hold readable text, each becoming one paragraph of output.
_HTML_BLOCK_TAGS = ["h1", "h2", "h3", "h4", "p", "li", "td", "th", "pre", "blockquote"]


class UnsupportedFileError(ValueError):
    """The file's extension isn't in SUPPORTED_FORMATS."""


def is_supported(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_FORMATS


def load_file(path: Path, source: str) -> list[Document]:
    """Read one file into Documents.

    `source` is the name we show to users and in citations (e.g. 'products/manual.pdf'),
    usually the path relative to the folder being ingested.
    """
    file_format = SUPPORTED_FORMATS.get(path.suffix.lower())
    if file_format is None:
        raise UnsupportedFileError(f"Unsupported file type: {path.name}")

    base = {"source": source, "format": file_format}

    if file_format == "pdf":
        # One Document per page, so answers can cite "page 3".
        reader = PdfReader(path)
        pages = []
        for number, page in enumerate(reader.pages, start=1):  # like Swift's .enumerated()
            text = (page.extract_text() or "").strip()
            if text:  # scanned pages without a text layer come back empty
                pages.append(Document(page_content=text, metadata={**base, "page": number}))
        return pages

    if file_format == "docx":
        paragraphs = [p.text for p in DocxFile(str(path)).paragraphs if p.text.strip()]
        text = "\n\n".join(paragraphs)
    elif file_format == "html":
        text = html_to_text(path.read_text(encoding="utf-8"))
    else:  # markdown and plain text are already text
        text = path.read_text(encoding="utf-8")

    text = text.strip()
    return [Document(page_content=text, metadata=base)] if text else []


def html_to_text(html: str) -> str:
    """Visible text of an HTML page, with menus, scripts and footers removed.

    Headings become Markdown headings (`<h2>Battery</h2>` -> `## Battery`) so the chunker
    can split HTML by section exactly like a Markdown file.
    """
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_HTML_NOISE_TAGS):
        tag.decompose()  # delete the tag and everything inside it
    # Prefer the <main> content if the page has one.
    root = soup.find("main") or soup.body or soup

    blocks = []
    for element in root.find_all(_HTML_BLOCK_TAGS):
        # Collapse the HTML's line wraps and indentation into single spaces.
        text = " ".join(element.get_text().split())
        if not text:
            continue
        if element.name in ("h1", "h2", "h3", "h4"):
            text = "#" * int(element.name[1]) + " " + text
        elif element.name == "li":
            text = "- " + text
        blocks.append(text)
    return "\n\n".join(blocks)
