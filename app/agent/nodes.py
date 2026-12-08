"""The graph's nodes: each is an async function `state -> partial state update`.

  rewrite_query -> retrieve -> grade --relevant--> generate --> END
        ^                        |
        |---- not relevant, -----|
        |     tries left         |
                                 +--no tries left--> escalate --> END
"""

import asyncio
from dataclasses import asdict
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from pydantic import BaseModel, Field

from app.agent.answer import agenerate, format_sources
from app.agent.llm import utility_model
from app.agent.prompts import ESCALATION_REPLY, GRADE_PROMPT, REWRITE_PROMPT, REWRITE_RETRY_HINT
from app.agent.state import AgentState
from app.core.config import HISTORY_MESSAGES, MAX_SEARCH_ATTEMPTS, UTILITY_MODEL_NAME
from app.core.models import Model
from app.db import repository
from app.db.session import get_engine
from app.metering.token_meter import usage_from_metadata
from app.retrieval.retriever import RetrievedChunk, aretrieve


def _history(state: AgentState) -> list[BaseMessage]:
    """Earlier turns (everything except the latest customer message), most recent last."""
    return state.get("messages", [])[:-1][-HISTORY_MESSAGES:]


def _chunks(state: AgentState) -> list[RetrievedChunk]:
    return [RetrievedChunk(**data) for data in state.get("chunks", [])]


def _usage(state: AgentState, model: Model, message: AIMessage) -> list[dict]:
    return [*state.get("usage", []), usage_from_metadata(model, message.usage_metadata).to_dict()]


# ---------------------------------------------------------------- 1. rewrite the question

async def rewrite_query(state: AgentState) -> dict:
    """Make the latest message searchable on its own.

    "How much does it cost?" means nothing to a search engine; with the conversation
    it becomes "Acme Plus membership price". First messages are usually fine as they
    are, so we skip the Claude call (saves time and money) unless this is a retry.
    """
    question = state["question"]
    attempts = state.get("attempts", 0)
    if attempts == 0 and not _history(state):
        return {"search_query": question}

    retry_hint = (REWRITE_RETRY_HINT.format(previous_query=state.get("search_query", ""))
                  if attempts > 0 else "")
    chain = REWRITE_PROMPT | utility_model()
    message = await chain.ainvoke({"company": state["company"], "history": _history(state),
                                   "question": question, "retry_hint": retry_hint})
    query = message.text.strip().strip('"') or question
    return {"search_query": query, "usage": _usage(state, Model.from_name(UTILITY_MODEL_NAME), message)}


# ---------------------------------------------------------------- 2. search the docs

async def retrieve(state: AgentState) -> dict:
    chunks = await aretrieve(UUID(state["tenant_id"]), state["search_query"])
    return {"chunks": [asdict(chunk) for chunk in chunks],
            "attempts": state.get("attempts", 0) + 1}


# ---------------------------------------------------------------- 3. are the results good enough?

class RelevanceGrade(BaseModel):
    """The grader's answer. Claude must reply with JSON matching this schema."""

    reason: str = Field(description="One short sentence explaining the verdict.")
    relevant: bool = Field(description="True if the passages are enough to answer the question.")


async def grade(state: AgentState) -> dict:
    """Ask a cheap model whether the retrieved chunks can answer the question.

    This is what lets the bot say "I don't know" reliably: instead of hoping the answer
    model refuses, a separate check decides before any reply is written.
    """
    chunks = _chunks(state)
    if not chunks:
        return {"relevant": False}

    # Structured output: `json_schema` makes the API return JSON that matches RelevanceGrade
    # exactly; include_raw=True also gives us the raw message, for token usage.
    grader = GRADE_PROMPT | utility_model().with_structured_output(
        RelevanceGrade, method="json_schema", include_raw=True)
    result = await grader.ainvoke({"sources": format_sources(chunks),
                                   "question": state["search_query"]})
    verdict: RelevanceGrade | None = result["parsed"]
    usage = _usage(state, Model.from_name(UTILITY_MODEL_NAME), result["raw"])
    # If parsing failed, give the answer model a chance (it can still say "I don't know").
    return {"relevant": verdict.relevant if verdict else True, "usage": usage}


def route_after_grade(state: AgentState) -> str:
    """Conditional edge: decide which node runs next. Returns the next node's name."""
    if state.get("relevant"):
        return "generate"
    if state.get("attempts", 0) < MAX_SEARCH_ATTEMPTS:
        return "rewrite_query"  # try once more with a different query
    return "escalate"


# ---------------------------------------------------------------- 4a. answer

async def generate(state: AgentState) -> dict:
    answer = await agenerate(state["company"], state["question"], _chunks(state), _history(state),
                             state.get("assistant_brief"), state.get("handoff_message"))
    citations = [{"number": c.number, "label": c.chunk.citation_label, "source": c.chunk.source}
                 for c in answer.citations]
    return {
        "answer": answer.text,
        "citations": citations,
        "messages": [AIMessage(content=answer.text)],  # appended by the add_messages reducer
        "usage": [*state.get("usage", []), *(u.to_dict() for u in answer.usage)],
    }


# ---------------------------------------------------------------- 4b. hand over to a human

async def escalate(state: AgentState) -> dict:
    """Record the question for the support team and tell the customer honestly."""
    def save() -> None:
        with get_engine().begin() as conn:
            repository.create_escalation(conn, UUID(state["tenant_id"]), state["thread_id"],
                                         state["question"], state.get("search_query"))

    # The database driver is blocking; run it on a worker thread so the event loop
    # (which may be serving other customers) isn't stalled. Like DispatchQueue.global().async.
    await asyncio.to_thread(save)
    reply = state.get("handoff_message") or ESCALATION_REPLY
    return {"answer": reply, "citations": [], "escalated": True,
            "messages": [AIMessage(content=reply)]}


def new_turn(question: str, tenant_id: UUID, company: str, thread_id: str,
             assistant_brief: str | None = None, handoff_message: str | None = None) -> AgentState:
    """The input for one customer message: resets this turn's working data."""
    return {
        "tenant_id": str(tenant_id), "company": company, "thread_id": thread_id,
        "assistant_brief": assistant_brief, "handoff_message": handoff_message,
        "messages": [HumanMessage(content=question)], "question": question,
        "search_query": "", "chunks": [], "attempts": 0, "relevant": False,
        "answer": "", "citations": [], "escalated": False, "usage": [],
    }
