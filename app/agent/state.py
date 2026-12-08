"""The agent's state: the data that flows through the graph and is saved between turns.

LangGraph passes ONE state dict from node to node. Each node returns only the keys it
changes, and LangGraph merges them in. Swift analogy: a `struct AppState` in a
reducer architecture (like TCA), where each node is a reducer returning state updates.

Everything here is saved by the checkpointer after every step, so it must be plain,
serializable data: we store chunks as dicts, not as RetrievedChunk objects.
"""

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    # --- who is asking (set on every turn by the caller) ---
    tenant_id: str
    company: str
    thread_id: str
    assistant_brief: str | None   # tenant's persona (None = default support assistant)
    handoff_message: str | None   # what to say when handing over (None = default)

    # --- the conversation, kept across turns by the checkpointer ---
    # `add_messages` is a *reducer*: a node returning {"messages": [msg]} APPENDS msg
    # instead of replacing the list. Every other key is simply overwritten.
    messages: Annotated[list[BaseMessage], add_messages]

    # --- this turn's working data (reset by the caller at the start of every turn) ---
    question: str              # the customer's latest message
    search_query: str          # standalone query used for retrieval (after rewriting)
    chunks: list[dict]         # retrieved chunks (asdict(RetrievedChunk))
    attempts: int              # searches done this turn
    relevant: bool             # grader's verdict on the latest search
    answer: str                # final reply text
    citations: list[dict]      # [{"number": 1, "label": "...", "source": "..."}]
    escalated: bool            # handed over to a human?
    usage: list[dict]          # Claude calls made this turn (CallUsage.to_dict())
