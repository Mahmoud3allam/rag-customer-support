"""Cost math tests (prices from app/core/models.py)."""

import pytest

from app.core.models import Model
from app.metering.token_meter import UsageTotals, usage_from_metadata


def test_sonnet_cost_counts_cached_input_at_cache_price() -> None:
    # LangChain's input_tokens INCLUDES the 1000 cache-read tokens.
    usage = usage_from_metadata(Model.SONNET, {
        "input_tokens": 3000, "output_tokens": 500,
        "input_token_details": {"cache_read": 1000},
    })
    assert usage.input_tokens == 2000
    # 2000 x $2 + 1000 x $0.10 + 500 x $10, per million tokens
    assert usage.cost_usd == pytest.approx((2000 * 2 + 1000 * 0.10 + 500 * 10) / 1e6)


def test_missing_usage_costs_nothing() -> None:
    assert usage_from_metadata(Model.HAIKU, None).cost_usd == 0


def test_totals_add_up_calls() -> None:
    totals = UsageTotals()
    totals.add(usage_from_metadata(Model.HAIKU, {"input_tokens": 100, "output_tokens": 10}))
    totals.add(usage_from_metadata(Model.HAIKU, {"input_tokens": 200, "output_tokens": 20}))
    assert (totals.input_tokens, totals.output_tokens) == (300, 30)
