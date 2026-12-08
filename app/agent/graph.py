"""The support agent as a LangGraph state machine, plus its Postgres-backed memory.

Why a graph instead of one chain? Support isn't a straight line: we may need to search
again, or give up and hand over to a human. A graph makes those branches explicit,
testable and visible (`python -m app.agent graph` prints a diagram).

Swift analogy: a state machine `enum Step { case rewrite, retrieve, grade, generate, escalate }`
with a `switch` deciding the next step, except LangGraph also saves the state after every
step (the checkpointer), so a conversation can continue later, even on another server.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.agent import nodes
from app.agent.state import AgentState
from app.core.config import get_settings


def build_graph(overrides: dict[str, Callable] | None = None) -> StateGraph:
    """Wire the nodes together. (Not compiled yet: compiling attaches the memory.)

    `overrides` swaps a node for another function, e.g. the eval suite replaces
    `escalate` so test questions don't create real escalations for the client.
    """
    node_functions = {
        "rewrite_query": nodes.rewrite_query,
        "retrieve": nodes.retrieve,
        "grade": nodes.grade,
        "generate": nodes.generate,
        "escalate": nodes.escalate,
        **(overrides or {}),
    }
    graph = StateGraph(AgentState)
    for name, function in node_functions.items():
        graph.add_node(name, function)

    graph.add_edge(START, "rewrite_query")
    graph.add_edge("rewrite_query", "retrieve")
    graph.add_edge("retrieve", "grade")
    # After grading, a function picks the next node: generate, search again, or escalate.
    graph.add_conditional_edges("grade", nodes.route_after_grade,
                                ["generate", "rewrite_query", "escalate"])
    graph.add_edge("generate", END)
    graph.add_edge("escalate", END)
    return graph


def thread_config(tenant_id: str, conversation_id: str) -> dict:
    """LangGraph keys saved memory by thread_id. Prefixing the tenant means one client can
    never load another client's conversation, even with a guessed conversation_id."""
    return {"configurable": {"thread_id": f"{tenant_id}:{conversation_id}"}}


@asynccontextmanager
async def open_agent() -> AsyncIterator[CompiledStateGraph]:
    """Open a connection pool, attach Postgres memory, and yield the ready-to-run agent.

    `async with open_agent() as agent:` guarantees the pool is closed afterwards,
    like Swift's `defer { pool.close() }`.
    """
    pool = AsyncConnectionPool(
        get_settings().psycopg_url,
        min_size=1,
        max_size=5,
        open=False,
        # Settings LangGraph's saver requires. prepare_threshold=None turns off prepared
        # statements, which connection poolers like Supabase's don't always support.
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )
    await pool.open()
    try:
        checkpointer = AsyncPostgresSaver(pool)
        yield build_graph().compile(checkpointer=checkpointer)
    finally:
        await pool.close()


async def setup_memory_tables() -> None:
    """Create LangGraph's checkpoint tables (run once: `python -m app.agent setup`)."""
    async with open_agent() as agent:
        await agent.checkpointer.setup()
