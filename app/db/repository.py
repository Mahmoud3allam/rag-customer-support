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
    # Settings (migration 0006). Defaults keep `Tenant(id, slug, name)` working in tests.
    assistant_brief: str | None = None
    handoff_message: str | None = None
    allowed_origins: tuple[str, ...] = ()
    daily_budget_usd: float = 1.0


# Every column a Tenant needs, in dataclass order. One place, so queries can't drift apart.
_TENANT_COLUMNS = ("t.id, t.slug, t.name, t.assistant_brief, t.handoff_message, "
                   "t.allowed_origins, t.daily_budget_usd")


def _tenant(row) -> Tenant:
    return Tenant(row[0], row[1], row[2], row[3], row[4],
                  tuple(row[5] or ()), float(row[6]))


@dataclass(frozen=True)
class ApiKeyOwner:
    tenant: Tenant
    kind: str  # "publishable" or "secret"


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
            returning id
        """),
        {"slug": slug, "name": name or slug},
    ).one()
    tenant = get_tenant_by_slug(conn, slug)
    assert tenant is not None  # we just inserted or found it
    return tenant


def get_tenant_by_slug(conn: Connection, slug: str) -> Tenant | None:
    row = conn.execute(
        text(f"select {_TENANT_COLUMNS} from tenants t where t.slug = :slug"), {"slug": slug}
    ).one_or_none()
    return _tenant(row) if row else None


def update_tenant_settings(conn: Connection, slug: str, *, assistant_brief: str | None = None,
                           handoff_message: str | None = None,
                           allowed_origins: list[str] | None = None,
                           daily_budget_usd: float | None = None) -> None:
    """Change only the settings passed (None = leave as is)."""
    conn.execute(
        text("""update tenants set
                  assistant_brief  = coalesce(:brief, assistant_brief),
                  handoff_message  = coalesce(:handoff, handoff_message),
                  allowed_origins  = coalesce(:origins, allowed_origins),
                  daily_budget_usd = coalesce(:budget, daily_budget_usd)
                where slug = :slug"""),
        {"slug": slug, "brief": assistant_brief, "handoff": handoff_message,
         "origins": allowed_origins, "budget": daily_budget_usd},
    )


def cost_today_usd(conn: Connection, tenant_id: UUID) -> float:
    """Claude spend for this tenant since midnight UTC (for the daily budget cap)."""
    total = conn.execute(
        text("""select coalesce(sum(cost_usd), 0) from usage_events
                where tenant_id = :tenant_id
                  and created_at >= date_trunc('day', now() at time zone 'utc') at time zone 'utc'"""),
        {"tenant_id": tenant_id},
    ).scalar_one()
    return float(total)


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


def create_escalation(conn: Connection, tenant_id: UUID, thread_id: str, question: str,
                      search_query: str | None) -> UUID:
    return conn.execute(
        text("""insert into escalations (tenant_id, thread_id, question, search_query)
                values (:tenant_id, :thread_id, :question, :query) returning id"""),
        {"tenant_id": tenant_id, "thread_id": thread_id, "question": question,
         "query": search_query},
    ).scalar_one()


def record_usage(conn: Connection, tenant_id: UUID, thread_id: str | None,
                 calls: list[dict]) -> None:
    """Save one row per Claude call (dicts from CallUsage.to_dict())."""
    if not calls:
        return
    conn.execute(
        text("""insert into usage_events (tenant_id, thread_id, model, input_tokens,
                    cache_read_tokens, cache_write_tokens, output_tokens, cost_usd)
                values (:tenant_id, :thread_id, :model, :input_tokens, :cache_read,
                        :cache_write, :output_tokens, :cost_usd)"""),
        [{"tenant_id": tenant_id, "thread_id": thread_id, **call} for call in calls],
    )  # a list of parameter dicts = one statement executed for many rows ("executemany")


def create_api_key(conn: Connection, tenant_id: UUID, kind: str, key_hash: str,
                   key_prefix: str) -> None:
    conn.execute(
        text("""insert into api_keys (tenant_id, kind, key_hash, key_prefix)
                values (:tenant_id, :kind, :hash, :prefix)"""),
        {"tenant_id": tenant_id, "kind": kind, "hash": key_hash, "prefix": key_prefix},
    )


def find_api_key_owner(conn: Connection, key_hash: str) -> ApiKeyOwner | None:
    """Who owns this (hashed) key? None if unknown or revoked."""
    row = conn.execute(
        text(f"""select {_TENANT_COLUMNS}, k.kind from api_keys k
                join tenants t on t.id = k.tenant_id
                where k.key_hash = :hash and k.revoked_at is null"""),
        {"hash": key_hash},
    ).one_or_none()
    return ApiKeyOwner(_tenant(row), row.kind) if row else None


def list_documents(conn: Connection, tenant_id: UUID) -> list[dict]:
    rows = conn.execute(
        text("""select id, source, status, chunk_count, error, created_at, updated_at
                from documents where tenant_id = :tenant_id order by source"""),
        {"tenant_id": tenant_id},
    ).mappings()  # rows as dict-like objects: row["source"]
    return [dict(row) for row in rows]


def delete_tenant_document(conn: Connection, tenant_id: UUID, document_id: UUID) -> bool:
    """Delete a document only if it belongs to this tenant. True if something was deleted."""
    result = conn.execute(
        text("delete from documents where id = :id and tenant_id = :tenant_id"),
        {"id": document_id, "tenant_id": tenant_id},
    )
    return result.rowcount > 0


def list_escalations(conn: Connection, tenant_id: UUID, status: str | None = None,
                     limit: int = 100) -> list[dict]:
    rows = conn.execute(
        text("""select id, thread_id, question, search_query, status, created_at
                from escalations
                where tenant_id = :tenant_id and (cast(:status as text) is null or status = :status)
                order by created_at desc limit :limit"""),
        {"tenant_id": tenant_id, "status": status, "limit": limit},
    ).mappings()
    return [dict(row) for row in rows]


def usage_summary(conn: Connection, tenant_id: UUID, days: int = 30) -> list[dict]:
    """Calls, tokens and cost per model over the last `days` days."""
    rows = conn.execute(
        text("""select model, count(*) as calls,
                       sum(input_tokens + cache_read_tokens + cache_write_tokens) as input_tokens,
                       sum(output_tokens) as output_tokens,
                       round(sum(cost_usd), 6) as cost_usd
                from usage_events
                where tenant_id = :tenant_id and created_at > now() - make_interval(days => :days)
                group by model order by model"""),
        {"tenant_id": tenant_id, "days": days},
    ).mappings()
    return [dict(row) for row in rows]


def mark_document_failed(conn: Connection, document_id: UUID, error: str) -> None:
    """Record the failure and remove any chunks that were written before it happened."""
    conn.execute(text("delete from chunks where document_id = :id"), {"id": document_id})
    conn.execute(
        text("""update documents set status = 'failed', error = :error, chunk_count = 0,
                updated_at = now() where id = :id"""),
        {"id": document_id, "error": error[:1000]},
    )
