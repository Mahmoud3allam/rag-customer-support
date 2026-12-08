"""Platform-owner endpoints: onboard a new client (tenant) and issue its API keys.

Protected by the X-Admin-Key header (ADMIN_API_KEY in .env). Only you, the platform
owner, use these; clients never see them.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.auth import require_admin
from app.api.keys import generate_key
from app.api.schemas import CreateKeyRequest, CreateKeyResponse, CreateTenantRequest, TenantResponse
from app.db import repository
from app.db.session import get_engine

# `dependencies=[...]` applies require_admin to EVERY route in this router.
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/tenants", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
def create_tenant(body: CreateTenantRequest) -> TenantResponse:
    with get_engine().begin() as conn:
        tenant = repository.get_or_create_tenant(conn, body.slug, body.name)
    return TenantResponse(id=str(tenant.id), slug=tenant.slug, name=tenant.name)


@router.post("/tenants/{slug}/keys", response_model=CreateKeyResponse,
             status_code=status.HTTP_201_CREATED)
def create_key(slug: str, body: CreateKeyRequest) -> CreateKeyResponse:
    new_key = generate_key(body.kind)
    with get_engine().begin() as conn:
        tenant = repository.get_tenant_by_slug(conn, slug)
        if tenant is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No tenant '{slug}'.")
        repository.create_api_key(conn, tenant.id, body.kind.value, new_key.key_hash,
                                  new_key.display_prefix)
    return CreateKeyResponse(key=new_key.plaintext, kind=body.kind, prefix=new_key.display_prefix)
