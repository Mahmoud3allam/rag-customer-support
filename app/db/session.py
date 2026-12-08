"""Database connection: one shared SQLAlchemy engine for the whole app.

An *engine* owns a pool of open connections to Supabase, so each query borrows one
instead of opening a new TCP + TLS connection (slow). Swift analogy: one shared
`URLSession` reused by every request, rather than a new session per call.
"""

from functools import lru_cache

from sqlalchemy import Engine, create_engine

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """The app-wide engine, created on first use."""
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,  # test a pooled connection before using it (Supabase drops idle ones)
        pool_size=5,
    )
