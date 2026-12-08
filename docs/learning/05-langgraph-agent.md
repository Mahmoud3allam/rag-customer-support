# 05 — The LangGraph support agent

```mermaid
graph TD;
  START([start]) --> rewrite_query
  rewrite_query --> retrieve
  retrieve --> grade
  grade -. relevant .-> generate
  grade -. not relevant, tries left .-> rewrite_query
  grade -. no tries left .-> escalate
  generate --> END([end])
  escalate --> END
```
Run it: `python -m app.agent chat acme` · Print the diagram: `python -m app.agent graph`

## Why a graph?
Milestone 4 was a straight line: retrieve, then answer. Real support needs **decisions**:
- A follow-up like "and can I cancel it?" can't be searched as it is, so it needs **rewriting** using the conversation.
- The search might find nothing useful, so we **grade** the results and **search again** with different words.
- If it still finds nothing, the right move is **escalating** to a human, not guessing.
- The conversation must be **remembered** across messages, processes and servers.

LangGraph models this as a **state machine**: nodes (steps) + edges (what runs next) + shared state.

## The pieces ([app/agent/](../../app/agent/))
| File | Role | Swift analogy |
|---|---|---|
| `state.py` | `AgentState` TypedDict, the data passed between nodes | `struct AppState` |
| `nodes.py` | 5 async functions `state -> partial update` + the router | reducers / use-case functions |
| `graph.py` | wires nodes and edges, attaches Postgres memory | the state machine definition |
| `service.py` | runs one turn, streams events, saves usage | a view model exposing an `AsyncStream` |

### Nodes
1. **rewrite_query** (Haiku): "how much is it?" → "Acme Plus membership price". Skipped on a first message,
   which saves a call. On a retry it's told "the last query failed, use broader terms".
2. **retrieve**: Milestone 3's vector search + rerank, using the rewritten query.
3. **grade** (Haiku, **structured output**): returns JSON matching the `RelevanceGrade` schema:
   `{"reason": "...", "relevant": true}`. `method="json_schema"` makes the API guarantee valid JSON.
4. **route_after_grade**: a plain Python function (no AI) returning the next node's name.
5. **generate** (Sonnet): Milestone 4's cited answer, now with conversation history.
6. **escalate**: saves a row in `escalations` and replies honestly. That table is also a report
   showing the client **what's missing from their help center**.

### State and reducers
Each node returns only the keys it changes. `messages` uses the `add_messages` **reducer**, so returning
`{"messages": [msg]}` *appends* the message. Every other key is replaced.

### Memory = checkpointer
`AsyncPostgresSaver` saves the whole state after **every node**, keyed by `thread_id`.
- Next turn, same `thread_id` → the conversation is restored. We tested this from a **new process**:
  "what was the yearly price of *that membership*?" was understood as Acme Plus.
- `thread_id = "<tenant_id>:<conversation_id>"`, so one client can never load another client's chat.
- LangGraph created its tables with RLS **off**. Supabase's security advisor flagged 4 ERRORs
  (conversations readable through the public API!), and migration `0004` fixed it. Lesson: **run the
  advisor after any library creates tables**.

## Streaming ([service.py](../../app/agent/service.py))
`agent.astream(..., stream_mode=["updates", "messages"])` yields:
- `updates`: "node X finished", shown as progress ("searching the help center…").
- `messages`: LLM tokens from *every* node. We keep only `generate`'s, and only `AIMessageChunk`s.
  The bug we hit: the full `AIMessage` the node saves also arrives on this stream, so every answer
  printed **twice**.

## Real conversation (scripted test)
| You | Search query used | Result |
|---|---|---|
| How much is Acme Plus? | (no rewrite: first message) | $49/yr or $5.99/mo [1] |
| and can I cancel it and get my money back? | "acme plus cancellation and refund policy" | 14-day full-refund rule [1] |
| Do you have a store in Paris? | 2 searches, both graded not relevant | escalated to a human |

The whole conversation cost about $0.007 in Claude usage (recorded in `usage_events`).

## Testing a graph without AI
[tests/test_agent_graph.py](../../tests/test_agent_graph.py) swaps every node for a fake (`monkeypatch`)
and uses `InMemorySaver`. It checks the *paths* (relevant → generate; 2 × irrelevant → escalate) and
the memory, all free and in milliseconds.

## Check yourself
1. Why is `route_after_grade` a normal function and not a Claude call?
2. What does the `add_messages` reducer change compared with a normal key?
3. Why does `thread_id` include the tenant id?
4. Why must everything in the state be plain data (dicts, strings), not custom objects?
