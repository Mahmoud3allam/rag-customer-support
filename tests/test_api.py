"""API tests with FastAPI's TestClient: real routing and validation, no database or AI.

`TestClient(app)` without `with` skips the startup lifespan, so no DB pool is opened.
Auth is replaced with `app.dependency_overrides`, FastAPI's built-in way to inject fakes.
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.auth import Caller, require_api_key
from app.api.keys import KeyKind, generate_key, hash_key
from app.api.main import app
from app.api.routes.chat import guard_chat
from app.api.routes.documents import safe_filename
from app.db.repository import Tenant

client = TestClient(app)
TENANT = Tenant(uuid4(), "acme", "Acme Gadgets")


@pytest.fixture
def as_key(request: pytest.FixtureRequest):
    """Pretend the caller sent a valid key of the given kind."""
    def use(kind: KeyKind) -> None:
        app.dependency_overrides[require_api_key] = lambda: Caller(TENANT, kind)
        # Skip the rate limit + budget check (it reads today's spend from the database).
        app.dependency_overrides[guard_chat] = lambda: Caller(TENANT, kind)
    yield use
    app.dependency_overrides.clear()


def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_chat_without_key_is_401() -> None:
    response = client.post("/v1/chat", json={"message": "hi"})
    assert response.status_code == 401


def test_publishable_key_cannot_list_documents(as_key) -> None:
    as_key(KeyKind.PUBLISHABLE)
    assert client.get("/v1/documents").status_code == 403


def test_publishable_key_can_read_widget_config(as_key) -> None:
    as_key(KeyKind.PUBLISHABLE)
    assert client.get("/v1/config").json() == {"company": "Acme Gadgets"}


def test_chat_validates_message(as_key) -> None:
    as_key(KeyKind.PUBLISHABLE)
    assert client.post("/v1/chat", json={"message": ""}).status_code == 422
    too_long = {"message": "x" * 2001}
    assert client.post("/v1/chat", json=too_long).status_code == 422
    bad_id = {"message": "hi", "conversation_id": "../other-tenant"}
    assert client.post("/v1/chat", json=bad_id).status_code == 422


def test_upload_rejects_unsupported_type(as_key) -> None:
    as_key(KeyKind.SECRET)
    files = {"file": ("virus.exe", b"MZ...", "application/octet-stream")}
    assert client.post("/v1/documents", files=files).status_code == 415


def test_admin_requires_admin_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_API_KEY", "right-key")
    payload = {"slug": "newco", "name": "NewCo"}
    assert client.post("/admin/tenants", json=payload).status_code == 401
    wrong = client.post("/admin/tenants", json=payload, headers={"X-Admin-Key": "wrong"})
    assert wrong.status_code == 401


@pytest.mark.parametrize("raw, expected", [
    ("faq.md", "faq.md"),
    ("../../etc/passwd", "passwd"),
    ("C:\\Users\\me\\refund policy.pdf", "C__Users_me_refund policy.pdf"),
    ("..", "upload"),
])
def test_safe_filename(raw: str, expected: str) -> None:
    assert safe_filename(raw) == expected


def test_generated_keys_have_kind_prefix_and_matching_hash() -> None:
    key = generate_key(KeyKind.PUBLISHABLE)
    assert key.plaintext.startswith("pk_live_")
    assert key.display_prefix == key.plaintext[:12]
    assert key.key_hash == hash_key(key.plaintext) != key.plaintext
