"""Eval scoring math (no API calls)."""

from evals.run_eval import ItemResult, rate, summarize


def result(id: str, type: str, hit: bool | None, correct: bool, faithful: bool = True,
           escalated: bool = False) -> ItemResult:
    return ItemResult(id=id, type=type, question="q", answer="a", escalated=escalated,
                      searches=1, retrieved_sources=[], cited_sources=[], retrieval_hit=hit,
                      correct=correct, faithful=faithful, judge_reason="", latency_s=2.0,
                      cost_usd=0.001)


def test_rate_formats_count_and_percent() -> None:
    assert rate([True, True, False, True]) == "3/4 (75%)"
    assert rate([]) == "n/a"


def test_summary_splits_answerable_and_unanswerable() -> None:
    results = [
        result("a1", "answerable", hit=True, correct=True),
        result("a2", "answerable", hit=False, correct=False, escalated=True),
        result("u1", "unanswerable", hit=None, correct=True, escalated=True),
    ]

    summary = summarize(results)

    assert summary["retrieval_hit_rate"] == "1/2 (50%)"
    assert summary["answer_correctness"] == "1/2 (50%)"
    assert summary["unanswerable_handled"] == "1/1 (100%)"
    assert summary["escalated_answerable"] == "1/2 (50%)"  # unanswerable escalations don't count
    assert summary["total_cost_usd"] == 0.003
