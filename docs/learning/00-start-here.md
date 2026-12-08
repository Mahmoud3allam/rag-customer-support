# 00 — Start here: the whole system on one page

Read this first, then the numbered notes 01 → 08 in order. Each note explains one layer,
with Swift comparisons and check-yourself questions.

## The two journeys through the code

### Journey A: a client's document becomes searchable (offline, once per file)
```
POST /v1/documents (sk_ key)            app/api/routes/documents.py   upload_document()
  └─ auth: key → tenant                  app/api/auth.py               require_secret_key()
  └─ background task                     app/api/routes/documents.py   _ingest_upload()
       └─ ingest_file()                  app/ingestion/pipeline.py     hash → skip/replace → status
            ├─ load_file()               app/ingestion/loaders.py      file → Document(text, metadata)
            ├─ split_documents()         app/ingestion/chunking.py     headings → size → overlap
            └─ add_documents()           app/retrieval/vectorstore.py  Voyage embed → INSERT chunks
                 (with retry)            app/retrieval/resilience.py   rate limit → wait → retry
```

### Journey B: a customer asks a question (online, every message)
```
widget.js  fetch POST /v1/chat (pk_ key)            widget/widget.js
  └─ chat()                                         app/api/routes/chat.py      SSE response
       └─ stream_turn()                             app/agent/service.py        events + usage
            └─ LangGraph agent (memory in Postgres) app/agent/graph.py
                 ├─ rewrite_query  (Haiku)          app/agent/nodes.py + prompts.py
                 ├─ retrieve                        app/retrieval/retriever.py  vector search → rerank
                 ├─ grade          (Haiku, JSON)    app/agent/nodes.py
                 ├─ generate       (Sonnet)         app/agent/answer.py         cited answer
                 └─ escalate                        app/db/repository.py        escalations row
       ◄─ event: status / token / done   →  widget draws the answer live, with sources
```

## Layers (dependencies only point downward)
```
api/        HTTP: routes, auth, schemas            (FastAPI)
agent/      decisions: graph, nodes, prompts       (LangGraph, LangChain, Claude)
ingestion/  files → chunks                         (loaders, splitters)
retrieval/  vectors: store, search, rerank, retry  (PGVectorStore, Voyage)
metering/   tokens → dollars                       (pure math)
db/         SQL: engine, repository                (SQLAlchemy, Supabase Postgres)
core/       settings, model catalogue              (no imports from the app)
```
Like an iOS app: Views (api) → ViewModels (agent) → Services (retrieval, ingestion) → Persistence (db).

## Reading order (for learning from scratch)
| # | Read | Then run |
|---|---|---|
| 1 | `supabase/migrations/0002_core_schema.sql`, `app/core/config.py`, `app/db/session.py` | `python -m app.db` |
| 2 | `app/ingestion/loaders.py` → `chunking.py` → `pipeline.py` | `python -m app.ingestion acme sample_data/acme --dry-run --show 3` |
| 3 | `app/retrieval/vectorstore.py` → `retriever.py` | `python -m app.retrieval acme "refund?"` (+ `--no-rerank`) |
| 4 | `app/agent/prompts.py` → `llm.py` → `answer.py` | `python -m app.agent ask acme "..."` |
| 5 | `app/agent/state.py` → `nodes.py` → `graph.py` → `service.py` | `python -m app.agent chat acme` |
| 6 | `app/api/main.py` → `auth.py` → `routes/chat.py` → `routes/documents.py` | `uvicorn app.api.main:app --reload`, open `/docs` |
| 7 | `widget/widget.js` | `python -m app.api create-key acme publishable` → open `/demo?key=…` |
| 8 | `evals/run_eval.py`, `evals/results/latest.md` | `python -m evals.run_eval --limit 5` |
| — | `tests/` (each test file mirrors one module) | `python -m pytest -q` |

## The core ideas in one line each
- **RAG**: don't train the model on the client's docs; *find* the relevant passages at question time and hand them over.
- **Embedding**: text → 1024 numbers; similar meaning → nearby vectors.
- **Chunking**: small, focused pieces embed precisely; headings give context.
- **Vector search + rerank**: fast approximate shortlist, then a precise judge.
- **Grounding**: answer only from sources, cite them, say "I don't know" otherwise.
- **Agent graph**: explicit steps and branches (rewrite, retry, escalate) with saved memory.
- **Multi-tenancy**: every row and every query carries `tenant_id`; the key decides the tenant.
- **Evals**: you can't improve what you don't measure; a golden set + an LLM judge.
