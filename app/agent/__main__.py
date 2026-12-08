"""Agent CLI.

  python -m app.agent setup                                    # once: create memory tables
  python -m app.agent chat acme                                # talk to the support agent
  python -m app.agent ask acme "How long do refunds take?"     # one-shot RAG (Milestone 4)
  python -m app.agent graph                                    # print the graph (Mermaid)
"""

import argparse
import asyncio
import sys
import uuid

from app.agent.answer import aanswer
from app.agent.graph import build_graph, open_agent, setup_memory_tables
from app.agent.service import stream_turn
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


STEP_LABELS = {
    "rewrite_query": "understanding the question",
    "retrieve": "searching the help center",
    "grade": "checking the results",
    "escalate": "handing over to the support team",
}


async def chat(tenant: repository.Tenant, conversation_id: str | None) -> None:
    conversation_id = conversation_id or uuid.uuid4().hex[:12]
    print(f"Chatting with {tenant.name} support (conversation {conversation_id}).")
    print("Type a question, or 'quit'. Re-open later with --conversation to continue.\n")
    async with open_agent() as agent:
        while True:
            # input() blocks, so run it on a thread to keep the event loop free.
            question = (await asyncio.to_thread(input, "You: ")).strip()
            if question.lower() in {"quit", "exit", ""}:
                break
            print("Bot: ", end="", flush=True)
            async for event in stream_turn(agent, tenant.id, tenant.name,
                                           conversation_id, question):
                if event["type"] == "status" and event["step"] in STEP_LABELS:
                    print(f"[{STEP_LABELS[event['step']]}…] ", end="", flush=True)
                elif event["type"] == "token":
                    print(event["text"], end="", flush=True)
                elif event["type"] == "done":
                    if event["escalated"]:
                        print(event["answer"], end="")
                    print()
                    for citation in event["citations"]:
                        print(f"     [{citation['number']}] {citation['label']}")
                    print(f"     (searched: \"{event['search_query']}\", "
                          f"{event['searches']} search(es), ${event['cost_usd']:.5f})\n")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="create LangGraph's memory tables (run once)")
    commands.add_parser("graph", help="print the agent graph as a Mermaid diagram")
    chat_cmd = commands.add_parser("chat", help="interactive chat with memory")
    chat_cmd.add_argument("tenant")
    chat_cmd.add_argument("--conversation", help="continue an earlier conversation id")
    ask_cmd = commands.add_parser("ask", help="one-shot question (no memory)")
    ask_cmd.add_argument("tenant")
    ask_cmd.add_argument("question")
    args = parser.parse_args()
    setup_logging()

    try:
        if args.command == "graph":
            print(build_graph().compile().get_graph().draw_mermaid())
            return 0
        if args.command == "setup":
            asyncio.run(setup_memory_tables())
            print("Memory tables are ready.")
            return 0
        tenant = load_tenant(args.tenant)
        if tenant is None:
            print(f"Unknown tenant '{args.tenant}'.")
            return 1
        if args.command == "ask":
            asyncio.run(ask(tenant, args.question))
        elif args.command == "chat":
            asyncio.run(chat(tenant, args.conversation))
    except ConfigError as error:
        print(f"Config problem: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
