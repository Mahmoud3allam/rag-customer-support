"""Run one conversation turn through the agent: the single entry point for CLI and API.

`stream_turn` yields small events as the agent works, so a UI can show progress and
type the answer out live:

  {"type": "status", "step": "retrieve"}     a node finished (show "Searching the help center...")
  {"type": "token",  "text": "Refunds take"} a piece of the answer as Claude writes it
  {"type": "done",   ...TurnResult fields}   final answer, citations, cost

Swift analogy: an `AsyncStream<TurnEvent>` you consume with `for await event in ...`.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import asdict, dataclass
from uuid import UUID

from langchain_core.messages import AIMessageChunk
from langgraph.graph.state import CompiledStateGraph

from app.agent.graph import thread_config
from app.agent.nodes import new_turn
from app.db import repository
from app.db.session import get_engine


@dataclass(frozen=True)
class TurnResult:
    conversation_id: str
    answer: str
    citations: list[dict]
    escalated: bool
    search_query: str
    searches: int
    cost_usd: float

    def to_dict(self) -> dict:
        return asdict(self)


async def stream_turn(
    agent: CompiledStateGraph,
    tenant: repository.Tenant,
    conversation_id: str,
    question: str,
) -> AsyncIterator[dict]:
    tenant_id = tenant.id
    config = thread_config(str(tenant_id), conversation_id)
    thread_id = config["configurable"]["thread_id"]
    turn_input = new_turn(question, tenant_id, tenant.name, thread_id,
                          tenant.assistant_brief, tenant.handoff_message)

    # stream_mode "updates" -> one event per finished node; "messages" -> LLM tokens.
    async for mode, payload in agent.astream(turn_input, config,
                                             stream_mode=["updates", "messages"]):
        if mode == "updates":
            for node_name in payload:
                yield {"type": "status", "step": node_name}
        else:
            chunk, metadata = payload
            # Only stream the customer-facing answer, not the grader's JSON or the rewrite.
            # AIMessageChunk = a live piece of text; the full AIMessage the node saves to
            # state also arrives here afterwards, and would print the answer twice.
            if (metadata.get("langgraph_node") == "generate"
                    and isinstance(chunk, AIMessageChunk) and chunk.text):
                yield {"type": "token", "text": chunk.text}

    # The checkpointer saved the final state; read it back for the summary.
    state = (await agent.aget_state(config)).values
    usage = state.get("usage", [])
    await asyncio.to_thread(_save_usage, tenant_id, thread_id, usage)
    result = TurnResult(
        conversation_id=conversation_id,
        answer=state.get("answer", ""),
        citations=state.get("citations", []),
        escalated=state.get("escalated", False),
        search_query=state.get("search_query", ""),
        searches=state.get("attempts", 0),
        cost_usd=round(sum(call["cost_usd"] for call in usage), 6),
    )
    yield {"type": "done", **result.to_dict()}


async def run_turn(agent: CompiledStateGraph, tenant: repository.Tenant,
                   conversation_id: str, question: str) -> TurnResult:
    """Non-streaming version: wait for the whole turn and return the result."""
    async for event in stream_turn(agent, tenant, conversation_id, question):
        if event["type"] == "done":
            return TurnResult(**{k: v for k, v in event.items() if k != "type"})
    raise RuntimeError("agent finished without a result")


def _save_usage(tenant_id: UUID, thread_id: str, usage: list[dict]) -> None:
    with get_engine().begin() as conn:
        repository.record_usage(conn, tenant_id, thread_id, usage)
