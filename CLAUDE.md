# RAG Customer Support — project guide

A multi-client customer-support bot built on RAG: each client (tenant) uploads their documents,
and their bot answers only from those documents, with citations, handing off to a human when unsure.
Built while learning AI engineering. The owner is an experienced iOS/Swift developer:
when explaining Python, LangChain or LangGraph, compare it to Swift.

## How we work
Build one milestone at a time (see README roadmap). After each milestone: **stop**, walk through
what was built, recap the concept, give a command to run + a small exercise + 2–3 check questions,
write `docs/learning/NN-<topic>.md`, and **commit only after the owner approves**.
Never start the next milestone without a go-ahead.

## Run & test
- Python 3.11 in `.venv`. Add a package: `.venv/bin/pip install <pkg>` and add it to `Pipfile`.
- Test: `.venv/bin/python -m pytest` (no API or DB calls in tests).
- DB health check: `.venv/bin/python -m app.db`
- Ingest: `.venv/bin/python -m app.ingestion acme sample_data/acme` (`--dry-run` = chunk only, free)
- Retrieve: `.venv/bin/python -m app.retrieval acme "question"` (`--no-rerank` to compare)
- Ask: `.venv/bin/python -m app.agent ask acme "question"` (one-shot RAG answer with citations)
- Chat: `.venv/bin/python -m app.agent chat acme [--conversation ID]`; `setup` once; `graph` = Mermaid
- API: `.venv/bin/uvicorn app.api.main:app --reload` (docs at /docs). ADMIN_API_KEY in .env.
- Widget demo: `.venv/bin/python -m app.api create-key acme publishable` → open the printed /demo URL.
  Never commit a real key (demo.html reads it from the URL).
- Evals: `.venv/bin/python -m evals.run_eval [--limit N] [--only id,id]` → evals/results/latest.md.
  Costs ~$0.07 for 26 questions; ~20 min on the Voyage free tier. Re-run after any prompt,
  chunking or retrieval change and compare.
- Tenants: `acme` (fictional demo), `portfolio` (Mahmoud's real portfolio assistant). Real client data
  lives in git-ignored `tenant_data/`; NEVER commit it. Persona file: `tenant_data/portfolio-assistant.md`.
  Settings: `.venv/bin/python -m app.api configure-tenant <slug> --brief-file ... --origins ... --budget ...`
- Public chat is protected by origin check (pk_ keys), rate limit (app/api/ratelimit.py) and
  per-tenant daily budget (guard_chat in routes/chat.py), all before any AI call.
- Voyage account has no payment method: 3 requests/min. Ingestion retries with backoff
  (`EMBED_RETRY_DELAYS`); keep test runs small.
- Secrets in `.env` (see `.env.example`): ANTHROPIC_API_KEY, VOYAGE_API_KEY, DATABASE_URL, ADMIN_API_KEY.
  Never print, log or commit them.

## Stack
LangChain (loaders, splitters, `PGVectorStore`, `ChatAnthropic`) + LangGraph (agent flow) ·
Voyage AI `voyage-4` embeddings (1024 dims) + rerank · Supabase Postgres + pgvector ·
FastAPI + embeddable JS widget.

## Database (Supabase project `rag-support`, ref `monwikyuevhtlnbgxhle`)
- Schema changes = a new numbered file in `supabase/migrations/`, applied via the Supabase MCP
  `apply_migration`. Never edit an applied migration; add a new one.
- Every client-data row has `tenant_id`; **every query must filter by tenant**.
- RLS is on with no policies: only the backend (DB owner connection) reads/writes.
  Any library that creates tables (LangGraph did) needs RLS turned on: run the security advisor.
- `chunks` column names match LangChain `PGVectorStore` (`langchain_id`, `content`, `embedding`,
  `langchain_metadata`). `EMBEDDING_DIMENSIONS` in `app/core/config.py` must equal `vector(1024)`.

## Layout
```
app/core/        config.py (settings + tunables), models.py (Claude Model enum + prices), cli.py
app/db/          session.py (shared engine), repository.py (tenant/document SQL), __main__.py (health check)
app/ingestion/   loaders.py (file -> Documents), chunking.py, pipeline.py, __main__.py (CLI)
app/agent/       llm.py (ChatAnthropic per job), prompts.py (all prompts), answer.py (cited answers),
                 state.py + nodes.py + graph.py (LangGraph agent), service.py (run/stream a turn)
app/metering/    token_meter.py (usage_metadata -> USD)
app/api/         main.py (app, lifespan, CORS), auth.py (pk_/sk_/admin deps), keys.py, schemas.py,
                 routes/chat.py (SSE), routes/documents.py, routes/admin.py
app/retrieval/   vectorstore.py (Voyage embeddings + PGVectorStore over `chunks`),
                 retriever.py (tenant-filtered search + rerank), resilience.py (Voyage retry)
evals/           run_eval.py (agent + Haiku judge), datasets/acme_golden.jsonl, results/
widget/          widget.js (embeddable Shadow-DOM chat, SSE parser), demo.html (fictional store)
sample_data/acme/  fictional "Acme Gadgets" help center (demo tenant `acme`)
supabase/migrations/   numbered SQL migrations
docs/learning/   one note per milestone
tests/           pure-logic pytest tests
```
Dependencies point one way: `api → agent/ingestion → retrieval → db/core`, `ingestion → retrieval/db/core`.
`core` imports nothing from the app.

## Python best practices (same as ChatBot)
Type hints everywhere · snake_case / PascalCase / UPPER_CASE · absolute imports, stdlib → third-party
→ ours · short docstrings that say *why* · catch specific errors · no magic values (models and prices
in `app/core/models.py`, tunables in `app/core/config.py`) · `dataclass` for data, `Enum` for choices ·
4-space indent, lines under ~100 chars.

## Claude API rules
Model IDs only from the `Model` enum. Haiku for cheap steps (rewrite, grading, eval judge),
Sonnet for answers. Real API calls cost money: keep test runs tiny.
