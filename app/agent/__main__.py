"""Agent CLI.

  python -m app.agent ask acme "How long do refunds take?"     # one-shot RAG answer
"""

import argparse
import asyncio
import sys

from app.agent.answer import aanswer
from app.core.cli import setup_logging
from app.core.config import ConfigError
from app.db import repository
from app.db.session import get_engine


def load_tenant(slug: str) -> repository.Tenant | None:
    with get_engine().connect() as conn:
        return repository.get_tenant_by_slug(conn, slug)


def print_citations(citations: list) -> None:
    for citation in sorted(citations, key=lambda c: c.number):
        print(f"  [{citation.number}] {citation.chunk.citation_label}")


async def ask(tenant: repository.Tenant, question: str) -> None:
    answer = await aanswer(tenant.id, tenant.name, question)
    print(f"\n{answer.text}\n")
    if answer.citations:
        print("Sources:")
        print_citations(answer.citations)
    cost = sum(u.cost_usd for u in answer.usage)
    tokens_in = sum(u.input_tokens + u.cache_read + u.cache_write for u in answer.usage)
    print(f"\n({tokens_in} input / {sum(u.output_tokens for u in answer.usage)} output tokens, "
          f"${cost:.5f})")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    ask_cmd = commands.add_parser("ask", help="one-shot question (no memory)")
    ask_cmd.add_argument("tenant")
    ask_cmd.add_argument("question")
    args = parser.parse_args()
    setup_logging()

    try:
        tenant = load_tenant(args.tenant)
        if tenant is None:
            print(f"Unknown tenant '{args.tenant}'.")
            return 1
        if args.command == "ask":
            asyncio.run(ask(tenant, args.question))
    except ConfigError as error:
        print(f"Config problem: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
