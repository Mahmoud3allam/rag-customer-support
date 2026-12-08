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

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse

from app.agent.service import run_turn, stream_turn
from app.api.auth import Caller, require_widget_caller
from app.api.ratelimit import CHAT_LIMITER
from app.api.schemas import ChatRequest
from app.db import repository
from app.db.session import get_engine

router = APIRouter(prefix="/v1", tags=["chat"])
logger = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    """The visitor's IP. Behind a hosting proxy (Render, Fly...), the real address is the
    first entry of X-Forwarded-For; request.client would be the proxy itself."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def guard_chat(request: Request, caller: Caller = Depends(require_widget_caller)) -> Caller:
    """Abuse and cost protection, checked before any AI work happens."""
    wait = CHAT_LIMITER.retry_after(f"{caller.tenant.id}:{client_ip(request)}")
    if wait:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "You're sending messages too quickly. Please wait a moment.",
                            headers={"Retry-After": str(int(wait) + 1)})
    with get_engine().connect() as conn:
        spent = repository.cost_today_usd(conn, caller.tenant.id)
    if spent >= caller.tenant.daily_budget_usd:
        logger.warning("tenant %s hit its daily budget ($%.2f)", caller.tenant.slug, spent)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "The assistant has reached its daily limit. Please try again tomorrow.")
    return caller


def sse(event: dict) -> str:
    """Format one Server-Sent Event."""
    return f"event: {event['type']}\ndata: {json.dumps(event, default=str)}\n\n"


@router.post("/chat")
async def chat(body: ChatRequest, request: Request, stream: bool = True,
               caller: Caller = Depends(guard_chat)):
    """Send a customer message. Streams SSE by default; `?stream=false` returns plain JSON."""
    agent = request.app.state.agent  # created once at startup (see main.py lifespan)
    conversation_id = body.conversation_id or uuid.uuid4().hex
    tenant = caller.tenant

    if not stream:
        result = await run_turn(agent, tenant, conversation_id, body.message)
        return result.to_dict()

    async def events() -> AsyncIterator[str]:
        yield sse({"type": "start", "conversation_id": conversation_id})
        try:
            async for event in stream_turn(agent, tenant, conversation_id, body.message):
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
def widget_config(caller: Caller = Depends(require_widget_caller)) -> dict:
    """What the widget needs to render: the company name for its header."""
    return {"company": caller.tenant.name}
