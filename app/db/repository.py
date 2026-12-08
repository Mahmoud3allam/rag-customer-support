"""Repository: plain-SQL reads and writes for tenants and documents.

Keeping SQL here (not scattered across the app) is like a Swift `Repository`/`Store`
type that hides Core Data: callers ask `find_document_by_hash(...)`, not "run this SQL".
Chunks are NOT written here: LangChain's PGVectorStore writes them (it also embeds).
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class Tenant:
    id: UUID
    slug: str
    name: str


@dataclass(frozen=True)
class DocumentRecord:
    id: UUID
    source: str
    content_hash: str
    status: str


def get_or_create_tenant(conn: Connection, slug: str, name: str | None = None) -> Tenant:
    """Fetch a tenant by slug, creating it if it doesn't exist yet."""
    row = conn.execute(
        text("""
            insert into tenants (slug, name) values (:slug, :name)
            on conflict (slug) do update set slug = excluded.slug  -- no-op, so RETURNING works
            returning id, slug, name
        """),
        {"slug": slug, "name": name or slug},
    ).one()
    return Tenant(*row)


def get_tenant_by_slug(conn: Connection, slug: str) -> Tenant | None:
    row = conn.execute(
        text("select id, slug, name from tenants where slug = :slug"), {"slug": slug}
    ).one_or_none()
    return Tenant(*row) if row else None


def find_document_by_hash(conn: Connection, tenant_id: UUID, content_hash: str) -> DocumentRecord | None:
    row = conn.execute(
        text("""select id, source, content_hash, status from documents
                where tenant_id = :tenant_id and content_hash = :hash"""),
        {"tenant_id": tenant_id, "hash": content_hash},
    ).one_or_none()
    return DocumentRecord(*row) if row else None


def delete_documents_by_source(conn: Connection, tenant_id: UUID, source: str) -> int:
    """Delete older versions of a file. Their chunks go too (`on delete cascade`)."""
    result = conn.execute(
        text("delete from documents where tenant_id = :tenant_id and source = :source"),
        {"tenant_id": tenant_id, "source": source},
    )
    return result.rowcount


def delete_document(conn: Connection, document_id: UUID) -> None:
    """Delete one document; its chunks go too (`on delete cascade`)."""
    conn.execute(text("delete from documents where id = :id"), {"id": document_id})


def create_document(conn: Connection, tenant_id: UUID, source: str, content_hash: str) -> UUID:
    return conn.execute(
        text("""insert into documents (tenant_id, source, content_hash, status)
                values (:tenant_id, :source, :hash, 'processing') returning id"""),
        {"tenant_id": tenant_id, "source": source, "hash": content_hash},
    ).scalar_one()


def mark_document_ready(conn: Connection, document_id: UUID, chunk_count: int) -> None:
    conn.execute(
        text("""update documents set status = 'ready', chunk_count = :count, error = null,
                updated_at = now() where id = :id"""),
        {"id": document_id, "count": chunk_count},
    )


def mark_document_failed(conn: Connection, document_id: UUID, error: str) -> None:
    """Record the failure and remove any chunks that were written before it happened."""
    conn.execute(text("delete from chunks where document_id = :id"), {"id": document_id})
    conn.execute(
        text("""update documents set status = 'failed', error = :error, chunk_count = 0,
                updated_at = now() where id = :id"""),
        {"id": document_id, "error": error[:1000]},
    )
