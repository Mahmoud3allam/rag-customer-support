"""Token meter: LangChain usage_metadata -> cost in USD, per call and per conversation.

Adapted from the ChatBot project. LangChain reports usage on every AIMessage as
`usage_metadata = {input_tokens, output_tokens, input_token_details: {cache_read, ...}}`.
Note: LangChain's `input_tokens` INCLUDES cached tokens; the API's raw field doesn't.
"""

from dataclasses import dataclass, field

from app.core.models import Model

PER_MILLION = 1_000_000


@dataclass(frozen=True)
class CallUsage:
    model: Model
    input_tokens: int      # uncached input
    cache_read: int
    cache_write: int
    output_tokens: int     # includes hidden thinking
    cost_usd: float

    def to_dict(self) -> dict:
        """Plain data (model as its ID string), safe to save in agent state or the database."""
        return {"model": self.model.value, "input_tokens": self.input_tokens,
                "cache_read": self.cache_read, "cache_write": self.cache_write,
                "output_tokens": self.output_tokens, "cost_usd": self.cost_usd}


def usage_from_metadata(model: Model, usage_metadata: dict | None) -> CallUsage:
    """Price one Claude call from LangChain's usage_metadata."""
    usage = usage_metadata or {}
    details = usage.get("input_token_details") or {}
    cache_read = details.get("cache_read") or 0
    cache_write = (details.get("cache_creation") or 0) \
        + (details.get("ephemeral_5m_input_tokens") or 0) \
        + (details.get("ephemeral_1h_input_tokens") or 0)
    total_input = usage.get("input_tokens") or 0
    uncached = max(total_input - cache_read - cache_write, 0)
    output = usage.get("output_tokens") or 0

    price = model.pricing(total_input)  # the whole prompt size picks Haiku's price tier
    cost = (uncached * price.input + cache_read * price.cache_read
            + cache_write * price.cache_write_5m + output * price.output) / PER_MILLION
    return CallUsage(model, uncached, cache_read, cache_write, output, cost)


@dataclass
class UsageTotals:
    """Running totals, e.g. for one question that made several Claude calls."""

    calls: list[CallUsage] = field(default_factory=list)

    def add(self, call: CallUsage) -> None:
        self.calls.append(call)

    @property
    def cost_usd(self) -> float:
        return sum(call.cost_usd for call in self.calls)

    @property
    def input_tokens(self) -> int:
        return sum(c.input_tokens + c.cache_read + c.cache_write for c in self.calls)

    @property
    def output_tokens(self) -> int:
        return sum(call.output_tokens for call in self.calls)
