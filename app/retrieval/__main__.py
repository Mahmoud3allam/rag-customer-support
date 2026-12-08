"""Retrieval CLI: see which chunks a question finds.

  python -m app.retrieval acme "how long do refunds take?"
  python -m app.retrieval acme "how long do refunds take?" --no-rerank
  python -m app.retrieval acme "..." --full     # print whole chunks, not just the start
"""

import argparse
import asyncio
import logging
import sys

from app.core.config import RETRIEVE_TOP_K, ConfigError
from app.db import repository
from app.db.session import get_engine
from app.retrieval.retriever import aretrieve


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.retrieval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tenant", help="tenant slug, e.g. acme")
    parser.add_argument("question")
    parser.add_argument("-k", type=int, default=RETRIEVE_TOP_K, help="chunks to return")
    parser.add_argument("--no-rerank", action="store_true", help="vector search only")
    parser.add_argument("--full", action="store_true", help="print the full chunk text")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="  %(message)s")

    try:
        with get_engine().connect() as conn:
            tenant = repository.get_tenant_by_slug(conn, args.tenant)
        if tenant is None:
            print(f"Unknown tenant '{args.tenant}'. Ingest documents for it first.")
            return 1
        # asyncio.run(...) runs one async function to completion: like `Task { await ... }`
        # at the top level of a command-line Swift program.
        chunks = asyncio.run(aretrieve(tenant.id, args.question, top_k=args.k,
                                       rerank=not args.no_rerank))
    except ConfigError as error:
        print(f"Config problem: {error}")
        return 1

    print(f'\n"{args.question}"  ({tenant.name}, '
          f'{"vector search + rerank" if not args.no_rerank else "vector search only"})\n')
    for position, chunk in enumerate(chunks, start=1):
        scores = f"distance {chunk.distance:.3f}  vector rank {chunk.vector_rank:>2}"
        if chunk.relevance is not None:
            scores = f"rerank {chunk.relevance:.3f}  " + scores
        print(f"#{position}  {chunk.citation_label}\n    {scores}")
        text = chunk.content if args.full else chunk.content.replace("\n", " ")[:160] + "…"
        print(f"    {text}\n")
    if not chunks:
        print("No chunks found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
