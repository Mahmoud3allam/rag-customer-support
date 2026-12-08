"""API key generation and hashing. Pure functions, no database.

We never store a key itself, only its SHA-256 hash, like a password. If the database
leaked, the attacker would get hashes they can't turn back into working keys.
A key is shown to the client exactly once, when it's created.
"""

import hashlib
import secrets
from dataclasses import dataclass
from enum import Enum


class KeyKind(Enum):
    PUBLISHABLE = "publishable"  # pk_: safe in a web page, can only chat
    SECRET = "secret"            # sk_: server-side only, full access

    @property
    def prefix(self) -> str:
        return "pk_live_" if self is KeyKind.PUBLISHABLE else "sk_live_"


@dataclass(frozen=True)
class NewKey:
    plaintext: str   # give this to the client once; never store it
    key_hash: str    # store this
    display_prefix: str  # store this too, so a UI can show "pk_live_3fA9…"


def hash_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode()).hexdigest()


def generate_key(kind: KeyKind) -> NewKey:
    # secrets (not random) = cryptographically secure randomness, like SecRandomCopyBytes.
    plaintext = kind.prefix + secrets.token_urlsafe(32)
    return NewKey(plaintext, hash_key(plaintext), plaintext[:12])
