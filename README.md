# RAG Customer Support

A multi-tenant customer-support assistant: a business uploads its help docs, and its customers get
a chat widget that answers **only from those docs**, cites its sources, and hands off to a human
when it doesn't know.

**Stack:** Python · LangChain · LangGraph · Claude (Anthropic) · Voyage AI embeddings & rerank ·
Supabase Postgres + pgvector · FastAPI · vanilla-JS embeddable widget

## Roadmap
- [x] 1. Setup: project skeleton, Supabase + pgvector schema, config, health check
- [x] 2. Ingestion: load → chunk → embed → store
- [x] 3. Retrieval: tenant-filtered vector search + rerank
- [x] 4. Grounded answers with citations
- [ ] 5. LangGraph support agent (query rewrite, relevance grading, human handoff, memory)
- [ ] 6. FastAPI: tenants, API keys, document upload, streaming chat
- [ ] 7. Embeddable web chat widget
- [ ] 8. Evaluation suite (retrieval hit rate, faithfulness, correct "I don't know")

## Data model
```
tenants ──< api_keys
   │
   └────< documents ──< chunks (content + embedding vector(1024), HNSW cosine index)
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
```

`sample_data/acme/` is the help center of **Acme Gadgets, a fictional company** used for demos and evals.

Learning notes for each milestone are in [`docs/learning/`](docs/learning/).
