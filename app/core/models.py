"""Model layer: which Claude models the app can use, their prices and capabilities.

Pure data, no network calls, no printing. Every other layer imports from here.
Prices: USD per 1 million tokens, from platform.claude.com/docs/en/about-claude/pricing
(checked 2026-12-07). Update them here if Anthropic changes them.
"""

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)  # frozen=True -> immutable, like a Swift `struct` with only `let`s
class Pricing:
    input: float           # normal (uncached) input tokens
    output: float          # output tokens (reply + hidden thinking)
    cache_read: float      # input tokens served from the prompt cache
    cache_write_5m: float  # input tokens written to a 5-minute cache entry
    cache_write_1h: float  # input tokens written to a 1-hour cache entry


# Haiku 5.5 charges more when a single request's prompt is over 100K tokens.
LONG_PROMPT_THRESHOLD = 100_000  # underscores in numbers are allowed, like Swift's 100_000


class Model(Enum):
    """Like a Swift `enum Model: String`. Each case's raw value is the API model ID."""

    HAIKU = "claude-haiku-5-5"
    SONNET = "claude-sonnet-5-5"
    OPUS = "claude-opus-5-5"

    # --- computed properties (Swift: `var label: String { switch self { ... } }`) ---

    @property
    def label(self) -> str:
        return _INFO[self]["label"]

    @property
    def supports_fallback(self) -> bool:
        """Can the API retry a refused request on a fallback model? (Haiku can't.)"""
        return _INFO[self]["fallback"]

    def pricing(self, prompt_tokens: int = 0) -> Pricing:
        """Prices for one request. `prompt_tokens` matters only for Haiku's long-prompt tier."""
        long_tier = _INFO[self]["long_prompt_pricing"]
        if long_tier is not None and prompt_tokens > LONG_PROMPT_THRESHOLD:
            return long_tier
        return _INFO[self]["pricing"]

    @classmethod  # Swift: `static func from(name:)`
    def from_name(cls, name: str) -> "Model":
        """'sonnet' -> Model.SONNET. Raises ValueError for unknown names."""
        try:
            return cls[name.strip().upper()]
        except KeyError:
            choices = ", ".join(m.name.lower() for m in cls)
            raise ValueError(f"Unknown model '{name}'. Choose one of: {choices}") from None


# Lookup table used by the properties above (Python enums can't hold extra stored values
# per case as neatly as Swift associated values, so a dict keyed by case is the usual way).
_INFO = {
    Model.HAIKU: {
        "label": "Haiku 5.5",
        "fallback": False,
        "pricing": Pricing(input=0.10, output=0.50, cache_read=0.01,
                           cache_write_5m=0.125, cache_write_1h=0.20),
        "long_prompt_pricing": Pricing(input=0.50, output=2.50, cache_read=0.05,
                                       cache_write_5m=0.625, cache_write_1h=1.00),
    },
    Model.SONNET: {
        "label": "Sonnet 5.5",
        "fallback": True,
        "pricing": Pricing(input=2.00, output=10.00, cache_read=0.10,
                           cache_write_5m=2.50, cache_write_1h=4.00),
        "long_prompt_pricing": None,
    },
    Model.OPUS: {
        "label": "Opus 5.5",
        "fallback": True,
        "pricing": Pricing(input=4.00, output=20.00, cache_read=0.20,
                           cache_write_5m=5.00, cache_write_1h=8.00),
        "long_prompt_pricing": None,
    },
}
