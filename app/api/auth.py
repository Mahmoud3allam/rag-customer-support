"""Who is calling? FastAPI *dependencies* that turn an HTTP header into a tenant.

A dependency is a function FastAPI runs before your route, injecting its result:

    @router.get("/v1/documents")
    def list_docs(caller: Caller = Depends(require_secret_key)): ...

If the dependency raises HTTPException, the route never runs. Swift analogy: a property
wrapper or middleware that resolves `currentUser` before your handler is called.
"""

import hmac
import os
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status

from app.api.keys import KeyKind, hash_key
from app.db import repository
from app.db.session import get_engine


@dataclass(frozen=True)
class Caller:
    tenant: repository.Tenant
    kind: KeyKind


def _bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            "Missing API key. Send 'Authorization: Bearer <key>'.")
    return authorization.removeprefix("Bearer ").strip()


def require_api_key(authorization: str | None = Header(default=None)) -> Caller:
    """Any valid key (publishable or secret). Used by chat."""
    key = _bearer_token(authorization)
    with get_engine().connect() as conn:
        owner = repository.find_api_key_owner(conn, hash_key(key))
    if owner is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or revoked API key.")
    return Caller(owner.tenant, KeyKind(owner.kind))


def require_secret_key(caller: Caller = Depends(require_api_key)) -> Caller:
    """Only secret keys: documents, usage, escalations. A pk_ key from a web page can't."""
    if caller.kind is not KeyKind.SECRET:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "This endpoint needs a secret (sk_) key.")
    return caller


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    """Platform-owner endpoints (create tenants and keys). Key from ADMIN_API_KEY in .env."""
    expected = os.environ.get("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "Admin API disabled: set ADMIN_API_KEY in .env.")
    # compare_digest takes the same time whether the first or last character differs,
    # so an attacker can't guess the key one character at a time by timing responses.
    if not x_admin_key or not hmac.compare_digest(x_admin_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid admin key.")
