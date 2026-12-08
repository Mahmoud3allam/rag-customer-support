"""Client-facing management endpoints (secret key only): documents, escalations, usage."""

import re
import tempfile
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile, status

from app.api.auth import Caller, require_secret_key
from app.api.schemas import UploadResponse
from app.db import repository
from app.db.session import get_engine
from app.ingestion.loaders import SUPPORTED_FORMATS, is_supported
from app.ingestion.pipeline import ingest_file
from app.retrieval.vectorstore import get_vector_store

router = APIRouter(prefix="/v1", tags=["documents"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def safe_filename(name: str) -> str:
    """Keep only a plain file name: no folders, no '..', no odd characters.

    A file named '../../etc/passwd' must not escape our temp folder (path traversal).
    """
    name = Path(name).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name or "upload"


def _ingest_upload(tenant_id: UUID, path: Path, source: str) -> None:
    """Runs AFTER the response is sent (BackgroundTasks), on a worker thread."""
    try:
        ingest_file(tenant_id, path, source, get_vector_store())
    finally:
        path.unlink(missing_ok=True)  # always delete the temp copy
        path.parent.rmdir()


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED, response_model=UploadResponse)
async def upload_document(file: UploadFile, background: BackgroundTasks,
                          caller: Caller = Depends(require_secret_key)) -> UploadResponse:
    """Upload a help-center file. It's chunked and embedded in the background.

    Uploading a file with the same name again replaces the old version.
    """
    source = safe_filename(file.filename or "")
    if not is_supported(Path(source)):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            f"Supported types: {', '.join(sorted(SUPPORTED_FORMATS))}")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "File is larger than 10 MB.")

    folder = Path(tempfile.mkdtemp(prefix="rag-upload-"))
    path = folder / source
    path.write_bytes(data)
    # 202 Accepted now; embedding can take a while, so it happens after the response.
    background.add_task(_ingest_upload, caller.tenant.id, path, source)
    return UploadResponse(source=source)


@router.get("/documents")
def list_documents(caller: Caller = Depends(require_secret_key)) -> list[dict]:
    with get_engine().connect() as conn:
        return repository.list_documents(conn, caller.tenant.id)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: UUID, caller: Caller = Depends(require_secret_key)) -> None:
    """Delete a document and (by cascade) all its chunks: the bot forgets it immediately."""
    with get_engine().begin() as conn:
        if not repository.delete_tenant_document(conn, caller.tenant.id, document_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")


@router.get("/escalations")
def list_escalations(
    status_filter: Literal["open", "resolved"] | None = Query("open", alias="status"),
    caller: Caller = Depends(require_secret_key),
) -> list[dict]:
    """Questions the bot handed to a human: answer them, and add the missing info to the docs."""
    with get_engine().connect() as conn:
        return repository.list_escalations(conn, caller.tenant.id, status_filter)


@router.get("/usage")
def usage(days: int = 30, caller: Caller = Depends(require_secret_key)) -> dict:
    with get_engine().connect() as conn:
        rows = repository.usage_summary(conn, caller.tenant.id, days)
    for row in rows:
        # Postgres `numeric` arrives as Python Decimal (exact money math), which JSON would
        # send as a string; convert to a float for API consumers.
        row["cost_usd"] = float(row["cost_usd"] or 0)
    return {"days": days, "by_model": rows,
            "total_cost_usd": round(sum(row["cost_usd"] for row in rows), 6)}
