"""Agent graph tests: the REAL graph wiring, with fake nodes and in-memory checkpoints.

No Claude, no Voyage, no database. We replace each node function with a small fake
(monkeypatch), then check which path the graph takes. Like testing a Swift state machine
with mocked services.
"""

import asyncio
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app.agent import graph as graph_module
from app.agent import nodes
from app.agent.state import AgentState


class Recorder:
    """Remembers which nodes ran, in order."""

    def __init__(self) -> None:
        self.steps: list[str] = []


def install_fakes(monkeypatch: pytest.MonkeyPatch, grades: list[bool]) -> Recorder:
    """Fake every node. `grades` = the grader's verdicts, one per search."""
    recorder = Recorder()
    verdicts = iter(grades)

    async def rewrite_query(state: AgentState) -> dict:
        recorder.steps.append("rewrite_query")
        return {"search_query": f"query {state.get('attempts', 0) + 1}"}

    async def retrieve(state: AgentState) -> dict:
        recorder.steps.append("retrieve")
        return {"chunks": [], "attempts": state.get("attempts", 0) + 1}

    async def grade(state: AgentState) -> dict:
        recorder.steps.append("grade")
        return {"relevant": next(verdicts)}

    async def generate(state: AgentState) -> dict:
        recorder.steps.append("generate")
        return {"answer": "fake answer", "messages": [AIMessage(content="fake answer")]}

    async def escalate(state: AgentState) -> dict:
        recorder.steps.append("escalate")
        return {"answer": "escalated", "escalated": True,
                "messages": [AIMessage(content="escalated")]}

    for name, fake in [("rewrite_query", rewrite_query), ("retrieve", retrieve),
                       ("grade", grade), ("generate", generate), ("escalate", escalate)]:
        monkeypatch.setattr(nodes, name, fake)
    return recorder


def run(question: str, thread: str, app) -> dict:
    turn = nodes.new_turn(question, uuid4(), "Acme", thread)
    return asyncio.run(app.ainvoke(turn, {"configurable": {"thread_id": thread}}))


def compiled(saver: InMemorySaver | None = None):
    return graph_module.build_graph().compile(checkpointer=saver or InMemorySaver())


def test_relevant_results_go_straight_to_generate(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = install_fakes(monkeypatch, grades=[True])

    state = run("How long do refunds take?", "t1", compiled())

    assert recorder.steps == ["rewrite_query", "retrieve", "grade", "generate"]
    assert state["answer"] == "fake answer"


def test_irrelevant_results_retry_then_escalate(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = install_fakes(monkeypatch, grades=[False, False])

    state = run("Store in Paris?", "t2", compiled())

    assert recorder.steps == ["rewrite_query", "retrieve", "grade",
                              "rewrite_query", "retrieve", "grade", "escalate"]
    assert state["escalated"] is True


def test_second_search_can_succeed(monkeypatch: pytest.MonkeyPatch) -> None:
    recorder = install_fakes(monkeypatch, grades=[False, True])

    run("Hmm?", "t3", compiled())

    assert recorder.steps[-1] == "generate"
    assert recorder.steps.count("retrieve") == 2


def test_conversation_memory_keeps_all_turns(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fakes(monkeypatch, grades=[True, True])
    app = compiled(InMemorySaver())

    run("first question", "t4", app)
    state = run("second question", "t4", app)

    # 2 human + 2 AI messages: the checkpointer restored turn 1 before turn 2 ran.
    assert [m.type for m in state["messages"]] == ["human", "ai", "human", "ai"]


def test_route_after_grade() -> None:
    assert nodes.route_after_grade({"relevant": True, "attempts": 1}) == "generate"
    assert nodes.route_after_grade({"relevant": False, "attempts": 1}) == "rewrite_query"
    assert nodes.route_after_grade({"relevant": False, "attempts": 2}) == "escalate"
