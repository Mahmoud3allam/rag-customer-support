"""Grounded answering: retrieved chunks + question -> Claude's cited answer.

The chain, in LangChain's "LCEL" pipe syntax:

    ANSWER_PROMPT | answer_model()
    (fill the template)  (call Claude)

`a | b` builds a pipeline where a's output feeds b's input. Swift analogy: function
composition, or a Combine pipeline `prompt.map(...).flatMap(callClaude)`.
"""

import re
from dataclasses import dataclass, field
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage

from app.agent.llm import answer_model
from app.agent.prompts import ANSWER_PROMPT, DEFAULT_ASSISTANT_BRIEF, ESCALATION_REPLY
from app.core.config import ANSWER_MODEL_NAME
from app.core.models import Model
from app.metering.token_meter import CallUsage, usage_from_metadata
from app.retrieval.retriever import RetrievedChunk, aretrieve

_CITATION = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class Citation:
    number: int            # the [n] used in the answer text
    chunk: RetrievedChunk


@dataclass
class Answer:
    text: str
    citations: list[Citation]                     # the chunks actually cited, in order
    usage: list[CallUsage] = field(default_factory=list)


def format_sources(chunks: list[RetrievedChunk]) -> str:
    """Number the chunks so Claude can cite them: <source id="1" title="...">text</source>."""
    return "\n\n".join(
        f'<source id="{number}" title="{chunk.citation_label}">\n{chunk.content}\n</source>'
        for number, chunk in enumerate(chunks, start=1)
    )


def extract_citations(text: str, chunks: list[RetrievedChunk]) -> list[Citation]:
    """The sources Claude cited ([1], [3]...), in first-cited order, ignoring invalid numbers."""
    citations: list[Citation] = []
    seen: set[int] = set()
    for match in _CITATION.finditer(text):
        number = int(match.group(1))
        if 1 <= number <= len(chunks) and number not in seen:
            seen.add(number)
            citations.append(Citation(number, chunks[number - 1]))
    return citations


def answer_inputs(company: str, question: str, chunks: list[RetrievedChunk],
                  history: list[BaseMessage] | None = None,
                  assistant_brief: str | None = None,
                  handoff_message: str | None = None) -> dict:
    """The values that fill ANSWER_PROMPT's {placeholders}."""
    return {"company": company, "question": question,
            "assistant_brief": assistant_brief or DEFAULT_ASSISTANT_BRIEF.format(company=company),
            "handoff_message": handoff_message or ESCALATION_REPLY,
            "sources": format_sources(chunks), "history": history or []}


async def agenerate(company: str, question: str, chunks: list[RetrievedChunk],
                    history: list[BaseMessage] | None = None,
                    assistant_brief: str | None = None,
                    handoff_message: str | None = None) -> Answer:
    """Ask Claude to answer from these chunks."""
    chain = ANSWER_PROMPT | answer_model()
    message: AIMessage = await chain.ainvoke(answer_inputs(
        company, question, chunks, history, assistant_brief, handoff_message))
    # `.text` joins the text blocks only; thinking blocks (if any) are skipped.
    text = message.text
    usage = usage_from_metadata(Model.from_name(ANSWER_MODEL_NAME), message.usage_metadata)
    return Answer(text=text, citations=extract_citations(text, chunks), usage=[usage])


async def aanswer(tenant_id: UUID, company: str, question: str) -> Answer:
    """One-shot RAG: retrieve, then generate. (Milestone 5's agent adds memory and grading.)"""
    chunks = await aretrieve(tenant_id, question)
    return await agenerate(company, question, chunks)
