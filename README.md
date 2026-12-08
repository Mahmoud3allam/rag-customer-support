# RAG Customer Support

A multi-tenant customer-support assistant: a business uploads its help docs, and its customers get
a chat widget that answers **only from those docs**, cites its sources, and hands off to a human
when it doesn't know.

**Stack:** Python · LangChain · LangGraph · Claude (Anthropic) · Voyage AI embeddings & rerank ·
Supabase Postgres + pgvector · FastAPI · vanilla-JS embeddable widget

## How it works
```
 Client's docs ─► load ─► chunk (by heading, then size) ─► Voyage embed ─► Postgres/pgvector
                                                                               │ tenant-filtered
 Customer ─► widget ─► POST /v1/chat (SSE) ─► LangGraph agent                  │
                         rewrite question ─► vector search (top 20) ─► rerank (top 5)
                         grade relevance ─► Claude answers with [n] citations
                                        └─► or retries the search, then escalates to a human
```

**Highlights**
- **Multi-tenant by design:** every row and query is scoped by `tenant_id`, the API key decides the
  tenant, publishable (`pk_`) vs secret (`sk_`) keys, and Row Level Security locks down Supabase's public API.
- **Retrieval that holds up:** heading-aware chunking with contextual headers, two-stage retrieval
  (HNSW vector search, then a cross-encoder reranker), and pgvector iterative scans so filtering
  never starves small tenants.
- **Grounded answers:** numbered citations, a separate relevance grader (structured output) so the bot
  says "I don't know" instead of guessing, a prompt-injection guard, and human handoff with an
  escalation log that shows clients what's missing from their docs.
- **Production habits:** content-hash idempotent ingestion, document status tracking, retry with
  backoff, streaming responses, per-tenant cost metering, and Postgres-backed conversation memory.
- **Measured:** an evaluation suite with retrieval hit rate, LLM-judged correctness and faithfulness,
  and an "unanswerable handled" rate ([results below](#evaluation)).
- **Tested:** 45 tests, no network needed (fake graph nodes, dependency overrides, fake clocks).

📚 **Learning notes:** this project was built step by step while learning AI engineering. Start at
[docs/learning/00-start-here.md](docs/learning/00-start-here.md).

## Roadmap
- [x] 1. Setup: project skeleton, Supabase + pgvector schema, config, health check
- [x] 2. Ingestion: load → chunk → embed → store
- [x] 3. Retrieval: tenant-filtered vector search + rerank
- [x] 4. Grounded answers with citations
- [x] 5. LangGraph support agent (query rewrite, relevance grading, human handoff, memory)
- [x] 6. FastAPI: tenants, API keys, document upload, streaming chat
- [x] 7. Embeddable web chat widget
- [x] 8. Evaluation suite (retrieval hit rate, faithfulness, correct "I don't know")

## API
```bash
.venv/bin/uvicorn app.api.main:app --reload     # docs at http://127.0.0.1:8000/docs
```
| Method & path | Key | Purpose |
|---|---|---|
| `POST /v1/chat` | `pk_` / `sk_` | Chat; streams Server-Sent Events (`?stream=false` for JSON) |
| `GET /v1/config` | `pk_` / `sk_` | Widget settings (company name) |
| `POST /v1/documents` | `sk_` | Upload a help-center file (ingested in the background) |
| `GET /v1/documents`, `DELETE /v1/documents/{id}` | `sk_` | List / remove documents |
| `GET /v1/escalations?status=open` | `sk_` | Questions handed to a human (gaps in the docs) |
| `GET /v1/usage?days=30` | `sk_` | Claude calls, tokens and cost per model |
| `POST /admin/tenants`, `POST /admin/tenants/{slug}/keys` | `X-Admin-Key` | Onboard clients, issue keys |

Publishable keys (`pk_`) are safe to embed in a web page and can only chat; secret keys (`sk_`)
stay on the client's server. Keys are stored as SHA-256 hashes.

```bash
# Onboard a client and issue keys (ADMIN_API_KEY from .env)
curl -X POST localhost:8000/admin/tenants -H "X-Admin-Key: $ADMIN_API_KEY" \
     -H 'Content-Type: application/json' -d '{"slug":"acme","name":"Acme Gadgets"}'
curl -X POST localhost:8000/admin/tenants/acme/keys -H "X-Admin-Key: $ADMIN_API_KEY" \
     -H 'Content-Type: application/json' -d '{"kind":"publishable"}'
```

## Chat widget
One line on the client's website:
```html
<script src="https://YOUR-API/widget/widget.js" data-key="pk_live_..." defer></script>
```
A Shadow-DOM widget with streamed answers, citations and human-handoff notices. Demo:
```bash
.venv/bin/python -m app.api create-key acme publishable   # prints http://127.0.0.1:8000/demo?key=...
```

## Evaluation
26 hand-written questions over the demo help center: 20 answerable, and 6 that the docs can't answer
(including off-topic and a prompt-injection attempt). Haiku is the judge. Full per-question report:
[evals/results/latest.md](evals/results/latest.md).

| Metric | Result |
|---|---|
| Retrieval hit rate (expected source retrieved) | **20/20 (100%)** |
| Answer correctness (LLM judge vs reference) | **20/20 (100%)** |
| Faithfulness (every claim supported by sources) | **25/26 (96%)** |
| Unanswerable handled (declined/escalated, nothing invented) | **6/6 (100%)** |
| Answerable questions wrongly escalated | 0/20 |
| Cost for the whole run (agent + judge) | **$0.07** |

The one faithfulness miss: the shower answer was correct but added an unsupported remark about workouts.
The median latency in this run (28 s) is mostly Voyage free-tier rate-limit waits (3 requests/min);
the agent itself takes about 5 to 10 s per question.

```bash
.venv/bin/python -m evals.run_eval            # or --limit 5, --only refund-window,ceo
```

## Per-tenant settings and public-use protection
Each tenant can have its own persona and limits (`python -m app.api configure-tenant ...`):
`assistant_brief` (who the bot is), `handoff_message` (what it says when it can't answer),
`allowed_origins` (websites allowed to use its publishable key) and `daily_budget_usd`.
Chat requests are also rate-limited per visitor. The second tenant in practice is a **portfolio
assistant** that answers recruiters' questions about a developer from their resume and website
([learning note 09](docs/learning/09-real-tenant-portfolio.md)).

## Data model
```
tenants ──< api_keys
   ├────< documents ──< chunks (content + embedding vector(1024), HNSW cosine index)
   ├────< escalations   (questions handed to a human)
   └────< usage_events  (tokens + cost per Claude call)
+ LangGraph checkpoint tables (conversation memory, keyed "<tenant_id>:<conversation_id>")
```

## Getting started
```bash
PIPENV_VENV_IN_PROJECT=1 pipenv install --dev   # creates .venv/ with Python 3.11
cp .env.example .env        # fill in the keys
.venv/bin/python -m app.db  # check the database connection
.venv/bin/python -m pytest

# Ingest the sample help center for the demo tenant "acme"
.venv/bin/python -m app.ingestion acme sample_data/acme --dry-run   # preview chunks, free
.venv/bin/python -m app.ingestion acme sample_data/acme --name "Acme Gadgets"

# See which chunks a question retrieves (vector search + Voyage rerank)
.venv/bin/python -m app.retrieval acme "my earbuds only play in one ear"

# Ask for a grounded, cited answer from Claude
.venv/bin/python -m app.agent ask acme "How long do refunds take?"

# Chat with the LangGraph support agent (memory, query rewriting, grading, human handoff)
.venv/bin/python -m app.agent setup        # once: creates the conversation-memory tables
.venv/bin/python -m app.agent chat acme
```

## The support agent
```mermaid
graph TD;
  START([start]) --> rewrite_query --> retrieve --> grade
  grade -. relevant .-> generate --> END([end])
  grade -. not relevant, tries left .-> rewrite_query
  grade -. no tries left .-> escalate --> END
```
Conversations are stored per tenant in Postgres (LangGraph checkpointer). Questions the docs can't
answer are escalated to a human and logged, and every Claude call is metered per tenant.

`sample_data/acme/` is the help center of **Acme Gadgets, a fictional company** used for demos and evals.

Learning notes for each milestone are in [`docs/learning/`](docs/learning/).
