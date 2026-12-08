"""Claude models, configured once: which model, how much effort, safety fallbacks.

`ChatAnthropic` is LangChain's wrapper around the official `anthropic` SDK. It speaks
LangChain's common message format, so prompts, chains and LangGraph work with it directly.
"""

from functools import lru_cache

from langchain_anthropic import ChatAnthropic

from app.core.config import (
    ANSWER_EFFORT,
    ANSWER_MAX_TOKENS,
    ANSWER_MODEL_NAME,
    UTILITY_EFFORT,
    UTILITY_MODEL_NAME,
    get_settings,
)
from app.core.models import Model

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def build_chat_model(model: Model, effort: str, max_tokens: int = ANSWER_MAX_TOKENS) -> ChatAnthropic:
    options: dict = {}
    if model.supports_fallback:
        # If a safety check declines a request, the API retries it on a fallback model
        # inside the same call. Haiku has no server-side fallback, so it must not get these.
        options["betas"] = [FALLBACK_BETA]
        options["model_kwargs"] = {"fallbacks": "default"}
    return ChatAnthropic(
        model=model.value,
        max_tokens=max_tokens,
        # Effort controls how much Claude thinks before answering. Thinking is on by
        # default on current models; "low" keeps support replies fast and cheap.
        output_config={"effort": effort},
        api_key=get_settings().anthropic_api_key,
        max_retries=3,  # the SDK retries rate limits / overloads itself
        **options,
    )


@lru_cache(maxsize=1)
def answer_model() -> ChatAnthropic:
    """Writes the reply the customer reads."""
    return build_chat_model(Model.from_name(ANSWER_MODEL_NAME), ANSWER_EFFORT)


@lru_cache(maxsize=1)
def utility_model() -> ChatAnthropic:
    """Cheap helper for internal steps: query rewriting, relevance grading, eval judging."""
    return build_chat_model(Model.from_name(UTILITY_MODEL_NAME), UTILITY_EFFORT, max_tokens=2048)
