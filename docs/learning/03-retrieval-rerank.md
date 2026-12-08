# 03 — Retrieval: vector search + rerank

```
question ──► Voyage embed (input_type="query") ──► 1024 numbers
                                                     │
   SELECT ... FROM chunks WHERE tenant_id = :t  ◄────┘
   ORDER BY embedding <=> :q LIMIT 20                    ← stage 1: recall (HNSW index)
                                                     │
   Voyage rerank-3(question, each of the 20 chunks)  ◄┘  ← stage 2: precision
                                                     │
                          best 5 chunks ─────────────┘  → given to Claude (Milestone 4)
```
Run it: `python -m app.retrieval acme "my earbuds only play in one ear"` (add `--no-rerank` to compare).

## Stage 1: vector search (fast, approximate)
- The question is embedded with `input_type="query"`, and the chunks were embedded with `"document"`.
  Voyage tunes each side, because questions and answers are phrased differently.
- `<=>` is cosine distance. The HNSW index makes `ORDER BY ... LIMIT 20` fast.
- **Tenant filter = security.** `filter={"tenant_id": ...}` becomes `WHERE tenant_id = :id`. Acme can
  never retrieve another client's chunks, whatever the question.
- **The filtered-HNSW pitfall:** HNSW grabs ~40 nearest neighbours across *all* tenants and then
  filters. With many tenants, a small one could get 0 results. pgvector 0.8's
  `hnsw.iterative_scan = relaxed_order` keeps searching until enough rows pass the filter. Supabase
  doesn't allow setting it database-wide (we tried: `permission denied`), so `FilteredHNSWQueryOptions`
  runs `SET LOCAL` on every search.

## Stage 2: rerank (slow, precise)
An embedding model compresses the question and each chunk into vectors **separately** (a
"bi-encoder"), then compares the vectors. A **reranker** reads the question and the chunk **together**
(a "cross-encoder"), so it catches relevance that the vector comparison misses. It's too slow to run
on every chunk, but perfect for a shortlist of 20.

Real example from our data: *"my earbuds only play in one ear, what do I do?"*

| chunk | vector rank | after rerank |
|---|---|---|
| Only one earbud is playing | 1 | 1 (0.898) |
| Resetting the earbuds | 2 | 2 |
| warranty: how to make a claim | **10** | **4** |

The reranker decided a warranty claim is a sensible next step, which the vector search ranked low.

## Why not just give Claude all 43 chunks?
With 43 chunks you could. A real client has 10,000+ chunks. Retrieval keeps the prompt small,
which makes answers cheaper, faster and *more accurate*: models answer better with 5 relevant
passages than with 500 mostly irrelevant ones.

## Resilience
Each question costs 2 Voyage requests (embed + rerank). Without a payment method Voyage allows
3 requests per minute, so `acall_with_retry` waits 20s → 40s → 60s on a rate limit.
`resilience.py` is shared by ingestion and retrieval.

## Python ideas (Swift comparisons)
| Python | Swift |
|---|---|
| `async def aretrieve(...)` / `await ...` | `func retrieve(...) async` / `await` |
| `asyncio.run(main())` | `Task { await main() }` at the top level of a command-line program |
| `T = TypeVar("T")`, `Callable[[], T]` | generic `<T>` and the closure type `() -> T` |
| `@property def citation_label` | computed property `var citationLabel: String { ... }` |
| `lambda: store.asimilarity_search(...)` | the closure `{ store.similaritySearch(...) }` |

## Check yourself
1. Why do we fetch 20 candidates but show Claude only 5?
2. What's the difference between a bi-encoder (embeddings) and a cross-encoder (reranker)?
3. Without `iterative_scan`, why could a small tenant get zero results?
