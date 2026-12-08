"""Request/response shapes. Pydantic validates incoming JSON against these automatically.

Swift analogy: `Codable` structs, plus validation rules. A request that doesn't match gets
an automatic 422 error listing what's wrong, before our code runs.
"""

from pydantic import BaseModel, Field

from app.api.keys import KeyKind

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{1,40}$"
CONVERSATION_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, pattern=CONVERSATION_PATTERN,
                                        description="Omit to start a new conversation.")


class CreateTenantRequest(BaseModel):
    slug: str = Field(pattern=SLUG_PATTERN, examples=["acme"])
    name: str = Field(min_length=1, max_length=100, examples=["Acme Gadgets"])


class TenantResponse(BaseModel):
    id: str
    slug: str
    name: str


class CreateKeyRequest(BaseModel):
    kind: KeyKind = KeyKind.PUBLISHABLE


class CreateKeyResponse(BaseModel):
    key: str = Field(description="Shown only once. Store it safely.")
    kind: KeyKind
    prefix: str


class UploadResponse(BaseModel):
    source: str
    status: str = "accepted"
    detail: str = "Ingestion started. Check GET /v1/documents for its status."
