"""Chat endpoint: the one the widget calls. Streams the answer with Server-Sent Events.

SSE is a simple text format over a normal HTTP response that stays open:

    event: token
    data: {"type": "token", "text": "Refunds take"}

    event: done
    data: {"type": "done", "answer": "...", "citations": [...]}

Each event ends with a blank line. The browser reads them as they arrive, so the customer
sees the answer being typed. Swift analogy: URLSession's `bytes(for:)` + `for try await line in
bytes.lines`.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.agent.service import run_turn, stream_turn
from app.api.auth import Caller, require_api_key
from app.api.schemas import ChatRequest

router = APIRouter(prefix="/v1", tags=["chat"])
logger = logging.getLogger(__name__)


def sse(event: dict) -> str:
    """Format one Server-Sent Event."""
    return f"event: {event['type']}\ndata: {json.dumps(event, default=str)}\n\n"


@router.post("/chat")
async def chat(body: ChatRequest, request: Request, stream: bool = True,
               caller: Caller = Depends(require_api_key)):
    """Send a customer message. Streams SSE by default; `?stream=false` returns plain JSON."""
    agent = request.app.state.agent  # created once at startup (see main.py lifespan)
    conversation_id = body.conversation_id or uuid.uuid4().hex
    tenant = caller.tenant

    if not stream:
        result = await run_turn(agent, tenant.id, tenant.name, conversation_id, body.message)
        return result.to_dict()

    async def events() -> AsyncIterator[str]:
        yield sse({"type": "start", "conversation_id": conversation_id})
        try:
            async for event in stream_turn(agent, tenant.id, tenant.name,
                                           conversation_id, body.message):
                yield sse(event)
        except Exception:  # noqa: BLE001 — the stream has started; report errors in-band
            logger.exception("chat failed for tenant %s", tenant.slug)
            yield sse({"type": "error",
                       "message": "Sorry, something went wrong. Please try again."})

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",  # tell proxies (nginx) not to buffer the stream
    })


@router.get("/config")
def widget_config(caller: Caller = Depends(require_api_key)) -> dict:
    """What the widget needs to render: the company name for its header."""
    return {"company": caller.tenant.name}
