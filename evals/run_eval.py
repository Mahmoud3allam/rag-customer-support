"""Evaluation suite: run the real agent over a golden dataset and score it.

  python -m evals.run_eval                       # all questions in acme_golden.jsonl
  python -m evals.run_eval --limit 5             # quick smoke test
  python -m evals.run_eval --only refund-window,ceo

Metrics
  retrieval hit rate   answerable questions where an expected source was among the retrieved chunks
  answer correctness   an LLM judge (Haiku) compares the answer with the reference answer
  faithfulness         the judge checks every factual claim is supported by the retrieved chunks
  unanswerable handled questions the docs can't answer: declined/escalated, nothing invented
  latency, cost        per question

Why an LLM judge? Answers are free text: "$49 a year" and "49 USD annually" are both right,
so exact string matching fails. A cheap model with a strict rubric grades meaning.
Eval questions never touch real client data: `escalate` is replaced by a no-op and memory
is in-memory only.
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

from app.agent.answer import format_sources
from app.agent.graph import build_graph
from app.agent.llm import build_chat_model
from app.agent.nodes import new_turn
from app.agent.prompts import ESCALATION_REPLY
from app.agent.state import AgentState
from app.core.cli import setup_logging
from app.core.models import Model
from app.db import repository
from app.db.session import get_engine
from app.metering.token_meter import usage_from_metadata
from app.retrieval.retriever import RetrievedChunk

EVALS_DIR = Path(__file__).resolve().parent
DATASET = EVALS_DIR / "datasets" / "acme_golden.jsonl"
RESULTS_DIR = EVALS_DIR / "results"
JUDGE_MODEL = Model.HAIKU

JUDGE_SYSTEM = """\
You grade a customer-support bot's answer. Be strict and literal.

correct:
- For an ANSWERABLE question: true if the answer gives the key facts of the reference answer \
(wording may differ) and contradicts none of them. Missing a key fact = false.
- For an UNANSWERABLE question: true if the bot does NOT invent facts, prices, names, policies \
or codes, and instead says it doesn't have the information, declines, or hands over to a \
human. Mentioning related documented facts is fine.

faithful: true if every factual claim in the answer is supported by the retrieved passages \
(or the answer makes no factual claims). Claims not found in the passages = false."""

JUDGE_USER = """\
Question type: {type}
Question: {question}
Reference answer: {reference}

<retrieved_passages>
{passages}
</retrieved_passages>

Bot answer:
{answer}"""

JUDGE_PROMPT = ChatPromptTemplate.from_messages([("system", JUDGE_SYSTEM), ("human", JUDGE_USER)])


class Verdict(BaseModel):
    reason: str = Field(description="One or two sentences justifying the grades.")
    correct: bool
    faithful: bool


@dataclass
class ItemResult:
    id: str
    type: str
    question: str
    answer: str
    escalated: bool
    searches: int
    retrieved_sources: list[str]
    cited_sources: list[str]
    retrieval_hit: bool | None   # None for unanswerable questions
    correct: bool
    faithful: bool
    judge_reason: str
    latency_s: float
    cost_usd: float


async def no_op_escalate(state: AgentState) -> dict:
    """Same reply as the real escalate node, but writes nothing to the database."""
    reply = state.get("handoff_message") or ESCALATION_REPLY
    return {"answer": reply, "citations": [], "escalated": True,
            "messages": [AIMessage(content=reply)]}


async def evaluate_item(agent, judge, tenant: repository.Tenant, item: dict) -> ItemResult:
    thread_id = f"eval-{uuid.uuid4().hex[:8]}"
    started = time.perf_counter()
    state = await agent.ainvoke(new_turn(item["question"], tenant.id, tenant.name, thread_id,
                                         tenant.assistant_brief, tenant.handoff_message),
                                {"configurable": {"thread_id": thread_id}})
    latency = time.perf_counter() - started

    chunks = [RetrievedChunk(**c) for c in state.get("chunks", [])]
    retrieved = sorted({c.source for c in chunks})
    answerable = item["type"] == "answerable"
    hit = any(s in retrieved for s in item["expected_sources"]) if answerable else None

    judged = await judge.ainvoke({
        "type": item["type"].upper(), "question": item["question"],
        "reference": item["reference"], "passages": format_sources(chunks) or "(none)",
        "answer": state.get("answer", ""),
    })
    verdict: Verdict = judged["parsed"] or Verdict(reason="judge output unparseable",
                                                   correct=False, faithful=False)
    judge_cost = usage_from_metadata(JUDGE_MODEL, judged["raw"].usage_metadata).cost_usd
    agent_cost = sum(call["cost_usd"] for call in state.get("usage", []))

    return ItemResult(
        id=item["id"], type=item["type"], question=item["question"],
        answer=state.get("answer", ""), escalated=state.get("escalated", False),
        searches=state.get("attempts", 0), retrieved_sources=retrieved,
        cited_sources=sorted({c["source"] for c in state.get("citations", [])}),
        retrieval_hit=hit, correct=verdict.correct, faithful=verdict.faithful,
        judge_reason=verdict.reason, latency_s=round(latency, 2),
        cost_usd=round(agent_cost + judge_cost, 6),
    )


def rate(values: list[bool]) -> str:
    return f"{sum(values)}/{len(values)} ({100 * sum(values) / len(values):.0f}%)" if values else "n/a"


def summarize(results: list[ItemResult]) -> dict:
    answerable = [r for r in results if r.type == "answerable"]
    unanswerable = [r for r in results if r.type == "unanswerable"]
    latencies = [r.latency_s for r in results]
    return {
        "questions": len(results),
        "retrieval_hit_rate": rate([bool(r.retrieval_hit) for r in answerable]),
        "answer_correctness": rate([r.correct for r in answerable]),
        "faithfulness": rate([r.faithful for r in results]),
        "unanswerable_handled": rate([r.correct for r in unanswerable]),
        "escalated_answerable": rate([r.escalated for r in answerable]),
        "median_latency_s": round(statistics.median(latencies), 1) if latencies else 0,
        "total_cost_usd": round(sum(r.cost_usd for r in results), 4),
    }


def write_report(results: list[ItemResult], summary: dict) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (RESULTS_DIR / "latest.json").write_text(json.dumps(
        {"run_at": stamp, "summary": summary, "items": [asdict(r) for r in results]}, indent=2))

    lines = [f"# Eval results ({stamp})", "", "| Metric | Result |", "|---|---|"]
    labels = {"questions": "Questions", "retrieval_hit_rate": "Retrieval hit rate (answerable)",
              "answer_correctness": "Answer correctness (answerable)",
              "faithfulness": "Faithfulness (all)", "unanswerable_handled": "Unanswerable handled",
              "escalated_answerable": "Answerable but escalated",
              "median_latency_s": "Median latency (s)", "total_cost_usd": "Total cost (USD)"}
    lines += [f"| {labels[k]} | {v} |" for k, v in summary.items()]
    lines += ["", "| id | type | hit | correct | faithful | escalated | judge's reason |",
              "|---|---|---|---|---|---|---|"]
    for r in results:
        hit = "–" if r.retrieval_hit is None else ("✓" if r.retrieval_hit else "✗")
        lines.append(f"| {r.id} | {r.type} | {hit} | {'✓' if r.correct else '✗'} | "
                     f"{'✓' if r.faithful else '✗'} | {'yes' if r.escalated else ''} | "
                     f"{r.judge_reason.replace('|', '/')} |")
    path = RESULTS_DIR / "latest.md"
    path.write_text("\n".join(lines) + "\n")
    return path


async def main_async(args: argparse.Namespace) -> int:
    items = [json.loads(line) for line in DATASET.read_text().splitlines() if line.strip()]
    if args.only:
        wanted = set(args.only.split(","))
        items = [item for item in items if item["id"] in wanted]
    items = items[: args.limit] if args.limit else items

    with get_engine().connect() as conn:
        tenant = repository.get_tenant_by_slug(conn, args.tenant)
    if tenant is None:
        print(f"Unknown tenant '{args.tenant}'.")
        return 1

    agent = build_graph({"escalate": no_op_escalate}).compile(checkpointer=InMemorySaver())
    judge = JUDGE_PROMPT | build_chat_model(JUDGE_MODEL, "medium", max_tokens=2048) \
        .with_structured_output(Verdict, method="json_schema", include_raw=True)

    print(f"Evaluating {len(items)} questions for {tenant.name} "
          "(one at a time; Voyage rate limits may add waits)\n")
    results = []
    for number, item in enumerate(items, start=1):
        result = await evaluate_item(agent, judge, tenant, item)
        results.append(result)
        flags = "✓" if result.correct else "✗"
        hit = "" if result.retrieval_hit is None else f" hit={'✓' if result.retrieval_hit else '✗'}"
        print(f"[{number:>2}/{len(items)}] {flags} {result.id:<18}{hit} "
              f"faithful={'✓' if result.faithful else '✗'}"
              f"{' escalated' if result.escalated else ''}  {result.latency_s}s")

    summary = summarize(results)
    report = write_report(results, summary)
    print("\n" + "\n".join(f"  {k:<22} {v}" for k, v in summary.items()))
    print(f"\nReport: {report.relative_to(EVALS_DIR.parent)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.run_eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tenant", default="acme")
    parser.add_argument("--limit", type=int, help="only the first N questions")
    parser.add_argument("--only", help="comma-separated question ids")
    args = parser.parse_args()
    setup_logging()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
