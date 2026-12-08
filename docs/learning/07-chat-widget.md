# 07 — The embeddable chat widget

A client adds **one line** to their website:
```html
<script src="https://YOUR-API/widget/widget.js" data-key="pk_live_..." defer></script>
```
Try it locally:
```bash
.venv/bin/uvicorn app.api.main:app --reload
.venv/bin/python -m app.api create-key acme publishable    # prints the demo URL
# open http://127.0.0.1:8000/demo?key=pk_live_...
```

## How it works ([widget/widget.js](../../widget/widget.js), about 250 lines, no framework)
```
<script data-key> ─► read settings from document.currentScript.dataset
                 ─► create <div> + Shadow DOM (isolated styles) ─► launcher button + panel
user types ─► fetch POST /v1/chat (Authorization: Bearer pk_...)
          ─► readEvents(): parse the SSE stream chunk by chunk
               start  → save conversation_id in localStorage (survives refresh)
               status → "Searching the help center…"
               token  → append to the bot bubble (the answer appears as it's written)
               done   → final text + sources list + "Passed to our support team" tag
               error  → friendly error bubble
```

## Key decisions
- **Shadow DOM**: the widget's HTML and CSS sit in a sealed subtree. The client's `button { ... }`
  styles can't reach in, and ours can't leak out. iOS analogy: a self-contained child view
  controller that ignores the host's appearance proxies.
- **Why not `EventSource`?** The browser's built-in SSE client only does GET and can't send an
  `Authorization` header. So we use `fetch()` and parse `event:/data:` blocks from
  `response.body.getReader()`, the same pattern as Swift's `URLSession.bytes(for:)`.
- **XSS safety**: model output is *untrusted text*. `format()` escapes all HTML **first**, then adds
  only `<strong>`, `<sup>[n]</sup>` and `<br>`. Never put raw model output into `innerHTML`.
- **Publishable key only.** It's visible in the page source, and that's fine because it can only chat.
- **The demo reads the key from the URL** (`/demo?key=`), so no key is committed to GitHub.
- **Accessibility**: `aria-label`s, `aria-live="polite"` on messages, Esc closes, Enter sends,
  Shift+Enter adds a new line.

## Verified
- `/widget/widget.js` and `/demo` are served (200), and the CORS preflight from another origin is allowed.
- The widget's own `readEvents()` ran in Node against the live API: `start ×1, status ×4, token ×25, done ×1`,
  with a correct 2-step reset answer and 2 citations.

## Limits / next steps
- After a page refresh the *server* remembers the conversation, but earlier bubbles aren't redrawn.
  A `GET /v1/conversations/{id}` endpoint would fix that.
- Per-tenant allowed domains for publishable keys, and rate limiting per key and IP.

## Check yourself
1. Why must model output be escaped before it goes into `innerHTML`?
2. What does the Shadow DOM protect, in both directions?
3. Why can't the widget use `EventSource`?
