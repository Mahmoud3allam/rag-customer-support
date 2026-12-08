# 02 — Ingestion: load → chunk → embed → store

```
sample_data/acme/*.md|.html|.txt|.pdf|.docx
        │ loaders.py      file → Document(page_content, metadata{source, format, page})
        ▼
        │ chunking.py     Document → many small Documents (+ section, chunk_index)
        ▼
        │ Voyage voyage-4 each chunk → 1024 numbers (input_type="document")
        ▼
   Supabase `chunks`      content + embedding + tenant_id + document_id + source ...
```
Run it: `python -m app.ingestion acme sample_data/acme` (add `--dry-run` to only chunk, free).

## 1. Loading
Every format becomes the same thing: a LangChain **`Document`**, meaning text plus a metadata dict.
- PDF → one Document **per page** (so answers can say "page 3").
- HTML → menus, scripts and footers removed, and `<h2>` turned into `## ` so it chunks like Markdown.
- `source` (e.g. `products/aurora-earbuds-manual.md`) travels with every chunk, so we can cite it later.

## 2. Chunking: the most important RAG decision
**Why chunk?** An embedding is *one* vector per text. A whole manual as one vector "averages"
every topic, so no single question matches it well. Small chunks = one focused idea each, which
gives precise search, and Claude reads only what's relevant (cheaper and more accurate).

**Trade-off:**
| Too small (e.g. 100 chars) | Too big (e.g. 3000 chars) |
|---|---|
| loses context ("it lasts 5 days": *what* does?) | mixes topics, so the vector gets blurry |
| more chunks to search | Claude gets lots of irrelevant text |

**Our two-step strategy**
1. **Structure first:** cut at Markdown/HTML headings (`MarkdownHeaderTextSplitter`).
   A chunk never mixes "Refund timing" with "Exchanges".
2. **Size second:** `RecursiveCharacterTextSplitter(chunk_size=800, overlap=120)` cuts what's
   still too long, trying the gentlest boundary first: paragraph → line → sentence → word.
3. **Overlap** repeats the last ~120 characters of a chunk at the start of the next one, so a
   sentence cut at a boundary still appears whole somewhere.
4. **Contextual header:** each chunk starts with its heading path, e.g.
   `Refund and Return Policy > Items that cannot be returned`. Without it, "Gift cards" alone is
   ambiguous; with it, the embedding (and Claude) know what the list is about.

**What we observed:** chunk sizes 800 vs 1500 gave almost the same chunks (43 vs 42), because our
help-center sections are short and the heading split already made them small. On real
clients' long PDFs without headings, `chunk_size` matters much more.

## 3. Embedding and storing
`PGVectorStore.add_documents(chunks)` makes one call to Voyage per batch of up to 64 chunks,
then `INSERT`s each row. Metadata keys that match real columns (`tenant_id`, `document_id`,
`source`, `chunk_index`, `page`) go into those columns. The rest (`section`, `format`) goes into
the `langchain_metadata` JSON column.

## 4. Production habits we added
- **Idempotency:** a SHA-256 hash of each file's bytes. If it's unchanged and was ingested before,
  it's skipped (no cost). If the content changed, the old version and its chunks are deleted
  (`on delete cascade`) and the new one is ingested.
- **Status tracking:** `processing → ready | failed`, with the error saved, so a failure is
  visible and never leaves half-written chunks.
- **Retry with backoff:** Voyage without a payment method allows 3 requests/min. We hit the
  limit on the first run (3 files OK, 3 failed). Now temporary errors (rate limit, timeout,
  server down) wait 20s → 40s → 60s and retry. Permanent errors (bad key) fail immediately.
  Retrying is safe because the chunk IDs are fixed and the insert is an **upsert**.
- **A bug found by real use:** a re-run *skipped* files whose last attempt had failed (same hash).
  Fixed: only `ready` documents are skipped.

## Python ideas (Swift comparisons)
| Python | Swift |
|---|---|
| `Document(page_content=..., metadata={...})` | `struct Document { let pageContent: String; let metadata: [String: Any] }` |
| `on_result: Callable[[IngestResult], None]` | a closure parameter `onResult: (IngestResult) -> Void` |
| `with engine.begin() as conn:` | a transaction that commits at the end of the block, or rolls back if an exception is thrown |
| `for attempt, delay in enumerate(...)` | `for (attempt, delay) in delays.enumerated()` |
| `FakeVectorStore` in tests | a mock conforming to the same protocol |
| `monkeypatch.setattr(time, "sleep", ...)` | injecting a fake clock or scheduler |

## Check yourself
1. Why does the chunk start with `Refund and Return Policy > Return window`?
2. You change one word in `shipping.md` and re-run. What happens to its old chunks, and why
   are the other 5 files free?
3. Why is it safe to retry `add_documents` after a rate-limit error without creating duplicates?
