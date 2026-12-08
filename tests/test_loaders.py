"""Loader tests: small files written to pytest's temporary folder (`tmp_path`)."""

from pathlib import Path

import pytest
from docx import Document as DocxFile

from app.ingestion.loaders import UnsupportedFileError, html_to_text, load_file


def test_markdown_is_loaded_whole_with_metadata(tmp_path: Path) -> None:
    path = tmp_path / "faq.md"
    path.write_text("# FAQ\n\nHello there.\n", encoding="utf-8")

    [document] = load_file(path, "faq.md")  # unpacking also asserts exactly one document

    assert document.page_content == "# FAQ\n\nHello there."
    assert document.metadata == {"source": "faq.md", "format": "markdown"}


def test_html_drops_page_chrome_and_keeps_headings() -> None:
    html = """<html><head><script>track()</script><style>p{}</style></head><body>
        <nav>Home | Cart</nav>
        <main><h2>Battery   life</h2><p>Lasts <strong>5 days</strong>
        per charge.</p><ul><li>Fast charging</li></ul></main>
        <footer>© Acme</footer></body></html>"""

    text = html_to_text(html)

    assert text == "## Battery life\n\nLasts 5 days per charge.\n\n- Fast charging"


def test_docx_paragraphs_are_joined(tmp_path: Path) -> None:
    path = tmp_path / "policy.docx"
    docx = DocxFile()
    docx.add_paragraph("First paragraph.")
    docx.add_paragraph("")
    docx.add_paragraph("Second paragraph.")
    docx.save(str(path))

    [document] = load_file(path, "policy.docx")

    assert document.page_content == "First paragraph.\n\nSecond paragraph."


def test_empty_file_gives_no_documents(tmp_path: Path) -> None:
    path = tmp_path / "empty.txt"
    path.write_text("   \n", encoding="utf-8")

    assert load_file(path, "empty.txt") == []


def test_unsupported_extension_raises(tmp_path: Path) -> None:
    path = tmp_path / "photo.png"
    path.write_bytes(b"\x89PNG")

    with pytest.raises(UnsupportedFileError):
        load_file(path, "photo.png")
