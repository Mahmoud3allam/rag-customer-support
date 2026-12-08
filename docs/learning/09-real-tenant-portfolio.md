# 09 — A real tenant: the portfolio assistant

The platform's second tenant is not a company help center but a person: a portfolio assistant that
answers recruiters' questions about Mahmoud, from his resume and website. Same engine, different data
and persona. That's the point of multi-tenancy.

## Lesson 1: garbage in, garbage out (PDF extraction)
The resume PDF has a designed layout. Plain-text extraction (`pypdf`) **scrambled the bullet points**:
AlHilal Bank's achievements ("10+ squads", "cold launch 3.2s → 1.1s") came out under CirclePay, and
Mogo's "300,000 downloads" did too. Ingested as is, the bot would have confidently credited achievements
to the **wrong job**, with a citation that looked trustworthy.

The fix real RAG teams use: **clean the source**. We wrote `resume.md` with one heading per job and
project and every bullet under its correct job. The heading-aware chunker then turns each job into its
own chunks, with contextual headers like `Senior iOS Developer at AlHilal Bank > ...`.
Verified: "Which app got 300,000 downloads?" → Mogo ✓.

**Takeaway:** always *look at your chunks* (`--dry-run --show`). Most RAG quality problems are data
problems, not model problems.

## Lesson 2: one engine, many personas (migration 0006)
`tenants` gained:
| Column | Portfolio value | Used for |
|---|---|---|
| `assistant_brief` | "You are the assistant on Mahmoud Allam's portfolio…" | top of the answer prompt |
| `handoff_message` | "…contact Mahmoud by email or LinkedIn" | the reply when escalating, and the "don't know" hint |
| `allowed_origins` | localhost:5500, mahmoudallam.dev, www.… | which websites may use the `pk_` key |
| `daily_budget_usd` | 1.00 | maximum Claude spend per day |

The settings flow: `Tenant` → `stream_turn(agent, tenant, ...)` → `new_turn(...)` (agent state) → nodes →
`answer_inputs()` fills `{assistant_brief}` and `{handoff_message}` in `ANSWER_SYSTEM`.
Set them with `python -m app.api configure-tenant portfolio --brief-file ... --origins ... --budget 1`.
Persona instructions live **outside** the knowledge folder, so they don't get ingested as "facts".

## Lesson 3: going public means defending your wallet
A public chat box spends real money on every message. Three layers, cheapest first:
1. **Origin check** (`require_widget_caller`): a `pk_` key only works when the browser's `Origin` is on the
   tenant's list. Someone copying your key onto their site gets 403. Scripts can fake headers, hence layers 2 and 3.
2. **Rate limit** (`app/api/ratelimit.py`): a sliding window per tenant and visitor IP. 8 messages/minute
   and 40/hour, then **429** with `Retry-After`. Behind a hosting proxy, the IP comes from `X-Forwarded-For`.
3. **Daily budget** (`guard_chat`): if today's `usage_events` cost ≥ the budget → 429 "come back tomorrow".
   The worst case is capped at a known number of dollars per day.

All of this happens **before** any AI call, so rejected requests cost nothing. The widget now shows the
server's reason for 403/429 errors instead of a generic error.

## Check yourself
1. Why was the scrambled PDF dangerous even though every sentence in it was true?
2. Why does the origin check alone not stop a determined attacker, and what does?
3. Why must `portfolio-assistant.md` not be inside `tenant_data/portfolio/`?
