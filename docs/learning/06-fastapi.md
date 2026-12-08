# 06 — FastAPI: the product's API

Run it: `uvicorn app.api.main:app --reload` → interactive docs at http://127.0.0.1:8000/docs

```
                 ┌──────────── app/api/main.py (FastAPI app) ────────────┐
 widget (pk_) ──►│ POST /v1/chat ─► stream_turn() ─► LangGraph agent     │
                 │ GET  /v1/config                                       │
 client (sk_) ──►│ POST/GET/DELETE /v1/documents ─► ingestion (background)│
                 │ GET /v1/escalations · GET /v1/usage                   │
 you (admin) ───►│ POST /admin/tenants · POST /admin/tenants/{slug}/keys │
                 └───────────────────────────────────────────────────────┘
```

## Endpoints
| Method & path | Key | What it does |
|---|---|---|
| `POST /v1/chat` | pk or sk | Send a message. Streams **SSE** (`start`, `status`, `token`, `done`, `error`); `?stream=false` returns JSON |
| `GET /v1/config` | pk or sk | Company name, for the widget header |
| `POST /v1/documents` | sk | Upload a file → **202 Accepted**, ingested in the background |
| `GET /v1/documents` | sk | Files and their status (processing / ready / failed) |
| `DELETE /v1/documents/{id}` | sk | Remove a file; its chunks go by cascade, so the bot forgets it right away |
| `GET /v1/escalations?status=open` | sk | Questions handed to humans, i.e. gaps in the docs |
| `GET /v1/usage?days=30` | sk | Calls, tokens and cost per model |
| `POST /admin/tenants`, `POST /admin/tenants/{slug}/keys` | `X-Admin-Key` | Onboard a client, issue keys |

## The real end-to-end run
1. `POST /v1/chat` "Is the Nimbus OK for swimming in the sea?" streamed `status` events
   (rewrite_query → retrieve → grade → generate), then `done`: "Yes, rated 5 ATM… rinse after salt water [1]".
2. `GET /v1/escalations` showed "Do you have a store in Paris?" (from Milestone 5).
3. `POST /v1/documents stores.md` → 202, then `ready` a few seconds later.
4. The same question now gets "No store in Paris… showrooms in New York and Dubai [1]", **not escalated**.

**That loop is the business:** escalations show the client what's missing, they upload it, and the bot improves.

## Security decisions
- **Two key kinds** (like Stripe): `pk_` sits in public web pages and can only chat. `sk_` is server-only.
  A publishable key on `/v1/documents` gets **403** (tested live and in unit tests).
- **Keys stored as SHA-256 hashes**; the plaintext is shown once at creation.
- **Admin key compared with `hmac.compare_digest`**: constant time, so it can't be guessed by timing.
- **Tenant comes from the key, never from the request body**, so a client can't ask for another tenant's data.
- **Upload hygiene**: allowed file types (415 otherwise), 10 MB limit (413), and `safe_filename()` stops
  `../../etc/passwd` path traversal.
- **Validation by Pydantic**: empty or long messages and bad conversation ids → automatic **422**.
- **CORS `*`** is fine here because auth is a header key, not cookies. A next step would be
  per-tenant allowed domains for the publishable key.

## FastAPI concepts (Swift comparisons)
| FastAPI | Swift / iOS |
|---|---|
| Pydantic model (`ChatRequest`) | `Codable` struct + validation |
| `Depends(require_secret_key)` | middleware / property wrapper resolving `currentUser` before the handler |
| `lifespan` (open the agent once) | `didFinishLaunching` / `willTerminate` |
| `BackgroundTasks` | `Task.detached` after replying |
| `StreamingResponse` + SSE | `URLSession.bytes(for:)` + `for try await line in bytes.lines` |
| `app.dependency_overrides` in tests | injecting a mock service |

## Why SSE and not WebSockets?
The answer flows one way (server → browser), so SSE is plain HTTP, works through proxies, and is simple
to produce (`event: x\ndata: {...}\n\n`). WebSockets are for two-way, long-lived connections.

## Check yourself
1. Why can't the widget use the secret key?
2. Why does the upload return 202 instead of 201 or 200?
3. What would go wrong if the tenant id came from the JSON body instead of the API key?
