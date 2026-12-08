# 01 — Setup, Supabase and pgvector

## The big picture: what RAG is
An LLM only knows its training data. **RAG (Retrieval-Augmented Generation)** gives it a client's
own documents at question time:

```
OFFLINE (once per document)            ONLINE (every question)
document → chunks → embeddings ─┐      question → embedding → nearest chunks → Claude → answer
                                └──► vector database ◄──────────┘
```

## Embeddings
An **embedding** is a list of numbers (here 1024 of them, from Voyage `voyage-4`) that
represents what a text *means*. Texts with similar meaning point in similar directions, even if
they share no words ("refund" ≈ "get my money back").

**Cosine distance** measures the angle between two vectors: `0` = same direction (same meaning),
`1` = unrelated. Our health check shows a toy version with 3-number vectors:

| text | distance to "money back" `[1,0,0]` |
|---|---|
| refund policy | 0.006 |
| return an item | 0.037 |
| shipping times | 0.892 |
| reset your password | 1.000 |

## pgvector
A Postgres extension that adds:
- a `vector(n)` column type: we use `vector(1024)`, which must match the model's output size.
- distance operators: `<=>` cosine, `<->` Euclidean, `<#>` inner product.
- **HNSW indexes**: a graph of "neighbour" links between vectors. A search follows the graph
  instead of comparing against every row. It's approximate (it may occasionally miss the
  exact best result), but it stays fast at millions of rows.

Swift analogy: without an index the search is `chunks.sorted { $0.distance < $1.distance }` over
every row. HNSW is like a prebuilt spatial index (think `MKMapView` clustering), so you only look
nearby.

## Why Postgres and not a dedicated vector DB?
Chunks sit next to tenants, documents and API keys in one database, so one SQL query can do
"vector search **where tenant_id = X**" with transactions, foreign keys and cascade deletes.
Deleting a document deletes its chunks automatically (`on delete cascade`).

## Multi-tenancy and security
- Every client-data table has `tenant_id`. Every search will filter on it, so client A can
  never see client B's docs.
- **RLS on, no policies** → Supabase's public REST API (anon key) can't touch the tables.
  Our Python server connects as the DB owner and bypasses RLS.
- API keys are stored only as SHA-256 hashes (like passwords).

## Python ideas this milestone (Swift comparisons)
| Python | Swift |
|---|---|
| `@dataclass(frozen=True) class Settings` | `struct Settings` with only `let`s |
| `@lru_cache(maxsize=1) def get_settings()` | `static let shared = ...` (computed once, lazily) |
| SQLAlchemy `Engine` with a connection pool | one shared `URLSession` |
| `python -m app.db` runs `app/db/__main__.py` | an executable target's `main.swift` |
| migrations in `supabase/migrations/` | Core Data model versions + migrations |

## Check yourself
1. Why must `EMBEDDING_DIMENSIONS` equal the `1024` in `vector(1024)`?
2. What does the HNSW index trade away to get speed?
3. If we forgot `where tenant_id = ...` in a search, what would go wrong?
