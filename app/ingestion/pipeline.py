"""Ingestion pipeline: file -> load -> chunk -> embed -> store, for one tenant.

For each file:
  1. hash the bytes        -> unchanged file already ingested? skip it (saves embedding cost)
                              (a previous *failed* attempt is deleted and retried)
  2. delete older version  -> same file name, different content: replace it
  3. documents row         -> status 'processing'
  4. load + chunk          -> loaders.py, chunking.py
  5. embed + insert        -> PGVectorStore.add_documents (Voyage, then INSERT INTO chunks),
                              retried with growing waits if Voyage rate-limits us
  6. documents row         -> 'ready' with chunk_count, or 'failed' with the error
"""

import hashlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from uuid import UUID, uuid4

from langchain_core.documents import Document
from langchain_postgres import PGVectorStore
from voyageai import error as voyage_errors

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE, EMBED_RETRY_DELAYS
from app.db import repository
from app.db.session import get_engine
from app.ingestion.chunking import split_documents
from app.ingestion.loaders import is_supported, load_file

logger = logging.getLogger(__name__)  # the CLI decides where log messages go

# Temporary problems worth retrying. Anything else (bad key, bad input) fails immediately.
RETRYABLE_ERRORS = (
    voyage_errors.RateLimitError,
    voyage_errors.ServiceUnavailableError,
    voyage_errors.APIConnectionError,
    voyage_errors.Timeout,
)


class IngestStatus(Enum):
    INGESTED = "ingested"
    SKIPPED = "skipped (unchanged)"
    EMPTY = "skipped (no text)"
    FAILED = "failed"


@dataclass(frozen=True)
class IngestResult:
    source: str
    status: IngestStatus
    chunk_count: int = 0
    error: str | None = None


def file_hash(path: Path) -> str:
    """SHA-256 of the file's bytes: same bytes -> same hash, any change -> new hash."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_files(folder: Path) -> list[Path]:
    """All supported files under `folder`, recursively, in a stable order."""
    return sorted(p for p in folder.rglob("*") if p.is_file() and is_supported(p))


def load_and_chunk(
    path: Path, source: str, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP,
    respect_headings: bool = True,
) -> list[Document]:
    """Step 4 only: no database, no API. Used by ingestion and by --dry-run."""
    return split_documents(load_file(path, source), chunk_size, chunk_overlap, respect_headings)


def ingest_folder(
    tenant_id: UUID,
    folder: Path,
    vector_store: PGVectorStore,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
    on_result: Callable[[IngestResult], None] | None = None,
) -> list[IngestResult]:
    """Ingest every supported file in `folder` for one tenant.

    `on_result` is called after each file (like a Swift progress closure), so the CLI
    can print progress while the pipeline itself never prints.
    """
    results = []
    for path in find_files(folder):
        source = path.relative_to(folder).as_posix()
        result = ingest_file(tenant_id, path, source, vector_store, chunk_size, chunk_overlap)
        results.append(result)
        if on_result:
            on_result(result)
    return results


def ingest_file(
    tenant_id: UUID,
    path: Path,
    source: str,
    vector_store: PGVectorStore,
    chunk_size: int = CHUNK_SIZE,
    chunk_overlap: int = CHUNK_OVERLAP,
) -> IngestResult:
    engine = get_engine()
    content_hash = file_hash(path)

    # Steps 1-3 in one transaction: `engine.begin()` commits at the end of the block,
    # or rolls back if an exception escapes it.
    with engine.begin() as conn:
        existing = repository.find_document_by_hash(conn, tenant_id, content_hash)
        if existing and existing.status == "ready":
            return IngestResult(source, IngestStatus.SKIPPED)
        if existing:  # same bytes, but the last attempt failed or was interrupted
            repository.delete_document(conn, existing.id)
        repository.delete_documents_by_source(conn, tenant_id, source)
        document_id = repository.create_document(conn, tenant_id, source, content_hash)

    try:
        chunks = load_and_chunk(path, source, chunk_size, chunk_overlap)
        if not chunks:
            with engine.begin() as conn:
                repository.mark_document_failed(conn, document_id, "No text found in file")
            return IngestResult(source, IngestStatus.EMPTY)

        for chunk in chunks:
            # These keys match METADATA_COLUMNS, so they land in real (indexed) columns.
            chunk.metadata["tenant_id"] = tenant_id
            chunk.metadata["document_id"] = document_id
        # Our own chunk IDs (UUIDs), so re-running never creates duplicates by accident.
        add_with_retry(vector_store, chunks, ids=[str(uuid4()) for _ in chunks])
    except Exception as error:  # noqa: BLE001 — any failure must be recorded on the document
        with engine.begin() as conn:
            repository.mark_document_failed(conn, document_id, f"{type(error).__name__}: {error}")
        return IngestResult(source, IngestStatus.FAILED, error=str(error))

    with engine.begin() as conn:
        repository.mark_document_ready(conn, document_id, len(chunks))
    return IngestResult(source, IngestStatus.INGESTED, chunk_count=len(chunks))


def add_with_retry(
    vector_store: PGVectorStore,
    chunks: list[Document],
    ids: list[str],
    delays: tuple[int, ...] = EMBED_RETRY_DELAYS,
) -> None:
    """Embed + store chunks, waiting and retrying on temporary Voyage errors.

    Safe to retry: the IDs stay the same between attempts, and PGVectorStore upserts
    (INSERT ... ON CONFLICT DO UPDATE), so a retry never creates duplicate rows.
    """
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            vector_store.add_documents(chunks, ids=ids)
            return
        except RETRYABLE_ERRORS as error:
            if delay is None:  # out of retries: let the caller mark the document failed
                raise
            logger.warning("Voyage: %s. Retrying in %ss (attempt %s of %s)...",
                           type(error).__name__, delay, attempt, len(delays))
            time.sleep(delay)
