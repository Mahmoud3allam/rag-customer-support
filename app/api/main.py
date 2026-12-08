"""The FastAPI application: `uvicorn app.api.main:app --reload`

Interactive API docs are generated automatically at http://127.0.0.1:8000/docs.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent.graph import open_agent
from app.api.routes import admin, chat, documents
from app.core.cli import setup_logging
from app.core.config import get_settings

WIDGET_DIR = Path(__file__).resolve().parents[2] / "widget"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs once at startup (before `yield`) and once at shutdown (after it).

    We validate settings and open the agent (with its database pool) a single time and
    share it across all requests. Swift analogy: setup in `application(_:didFinishLaunching...)`
    and cleanup in `applicationWillTerminate`.
    """
    setup_logging()
    get_settings()  # fail fast at startup if .env is incomplete
    async with open_agent() as agent:
        app.state.agent = agent
        yield


app = FastAPI(
    title="RAG Customer Support API",
    description="Multi-tenant support bot: upload docs, chat with cited answers.",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS: browsers block a page on client-site.com from calling our API unless we allow it.
# The widget runs on our clients' websites, so chat must be callable from any origin.
# (Auth is by API key in a header, not cookies, so allowing all origins is safe here.)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(admin.router)

if WIDGET_DIR.is_dir():
    # Serve the embeddable widget (Milestone 7): <script src=".../widget/widget.js">
    app.mount("/widget", StaticFiles(directory=WIDGET_DIR), name="widget")


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}


@app.get("/demo", include_in_schema=False)
def demo_page() -> FileResponse:
    """A fake client website with the widget embedded (Milestone 7)."""
    return FileResponse(WIDGET_DIR / "demo.html")
