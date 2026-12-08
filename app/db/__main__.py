"""Health check: `python -m app.db`

Confirms we can reach Supabase, that pgvector is installed, that our tables exist,
and shows a tiny cosine-distance demo with hand-made 3-number vectors (free: no API call).
"""

import sys

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.core.config import ConfigError
from app.db.session import get_engine

EXPECTED_TABLES = {"tenants", "api_keys", "documents", "chunks"}

# Toy "embeddings": 3 numbers each instead of 1024. Similar meaning -> similar direction.
DEMO_SQL = """
with items(label, v) as (values
    ('refund policy',      '[0.9, 0.1, 0.0]'::extensions.vector),
    ('return an item',     '[0.8, 0.2, 0.1]'::extensions.vector),
    ('shipping times',     '[0.1, 0.9, 0.2]'::extensions.vector),
    ('reset your password','[0.0, 0.1, 0.9]'::extensions.vector)
)
select label, round((v operator(extensions.<=>) '[1, 0, 0]'::extensions.vector)::numeric, 3)
       as cosine_distance
from items
order by cosine_distance
"""


def main() -> int:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            version = conn.execute(
                text("select extversion from pg_extension where extname = 'vector'")
            ).scalar()
            tables = set(conn.execute(text(
                "select table_name from information_schema.tables where table_schema = 'public'"
            )).scalars())
            demo = conn.execute(text(DEMO_SQL)).all()
    except ConfigError as error:
        print(f"Config problem: {error}")
        return 1
    except OperationalError as error:
        print(f"Could not connect to Supabase: {error.orig}")
        return 1

    print(f"Connected. pgvector version: {version or 'NOT INSTALLED'}")
    missing = EXPECTED_TABLES - tables
    print(f"Tables: {', '.join(sorted(tables & EXPECTED_TABLES))}"
          + (f"  (missing: {', '.join(sorted(missing))})" if missing else ""))
    print("\nToy search for the question vector [1, 0, 0] ('how do I get my money back?'):")
    print("  smaller distance = closer meaning")
    for label, distance in demo:
        print(f"  {distance:>6}  {label}")
    return 0 if version and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
