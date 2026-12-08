"""App settings, read once from the environment (.env).

Swift analogy: a single immutable `struct Settings` built at launch from Info.plist / env,
instead of every file calling `ProcessInfo.processInfo.environment[...]` on its own.
Secrets live only in .env; tunable numbers (chunk size, top-k, ...) live here, not in code.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

# Voyage AI embedding model + vector size. The size MUST match the database column
# `chunks.embedding vector(1024)` in supabase/migrations/0002_core_schema.sql.
EMBEDDING_MODEL = "voyage-4"
EMBEDDING_DIMENSIONS = 1024

# Chunking defaults, measured in characters (~4 characters ≈ 1 token for English).
# Overlap repeats the end of one chunk at the start of the next, so a sentence cut at a
# boundary still appears whole in at least one chunk.
CHUNK_SIZE = 800
CHUNK_OVERLAP = 120

# When Voyage says "too many requests" (or is briefly down), wait this many seconds and
# retry, one wait per attempt. Growing waits = "exponential backoff". Without a payment
# method on file, Voyage allows only 3 requests per minute, hence the long waits.
EMBED_RETRY_DELAYS = (20, 40, 60)

# Retrieval: fetch FETCH_K candidates by vector similarity (fast, approximate), then let the
# reranker (slower, much more precise) pick the best TOP_K to show Claude.
RETRIEVE_FETCH_K = 20
RETRIEVE_TOP_K = 5
RERANK_MODEL = "rerank-3"

# Claude models per job (IDs and prices live in app/core/models.py).
# Cheap, fast steps (rewriting the question, grading relevance, eval judging) use Haiku;
# the answer the customer reads uses Sonnet.
ANSWER_MODEL_NAME = "sonnet"
UTILITY_MODEL_NAME = "haiku"
ANSWER_EFFORT = "low"     # support answers are short and grounded: little thinking needed
UTILITY_EFFORT = "low"
ANSWER_MAX_TOKENS = 4096

# Support agent (LangGraph): how many searches before handing over to a human, and how many
# earlier messages to show Claude as conversation context.
MAX_SEARCH_ATTEMPTS = 2
HISTORY_MESSAGES = 10

# The table LangChain's PGVectorStore reads and writes (see 0002_core_schema.sql).
CHUNKS_TABLE = "chunks"


class ConfigError(RuntimeError):
    """A required setting is missing or malformed."""


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    voyage_api_key: str
    database_url: str  # SQLAlchemy form: postgresql+psycopg://...

    @property
    def psycopg_url(self) -> str:
        """Plain `postgresql://` form, for libraries that use psycopg directly (LangGraph)."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def normalize_database_url(url: str) -> str:
    """Make a Supabase/Postgres URL usable by SQLAlchemy with the psycopg 3 driver.

    Supabase gives `postgresql://...`; SQLAlchemy would then look for the old psycopg2
    driver, so we name the driver explicitly: `postgresql+psycopg://...`.
    """
    url = url.strip()
    for prefix in ("postgresql+psycopg://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    raise ConfigError("DATABASE_URL must start with postgresql:// or postgres://")


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or "[YOUR-PASSWORD]" in value:
        raise ConfigError(f"{name} is not set. Add it to .env (see .env.example).")
    return value


@lru_cache(maxsize=1)  # computed once, then reused: like a Swift `static let shared`
def get_settings() -> Settings:
    """Load .env and validate every required setting, failing fast with a clear message."""
    load_dotenv()
    return Settings(
        anthropic_api_key=_require("ANTHROPIC_API_KEY"),
        voyage_api_key=_require("VOYAGE_API_KEY"),
        database_url=normalize_database_url(_require("DATABASE_URL")),
    )
