"""Cryptographic primitives: password hashing and opaque tokens.

Passwords
    Hashed with Argon2id through ``pwdlib``. Argon2 is memory-hard, which
    makes GPU and ASIC brute force expensive. Each hash embeds its own random
    salt and parameters, so the same password never produces the same hash
    twice, and parameters can be strengthened later: :func:`verify_password`
    reports when a stored hash should be upgraded.

Tokens
    Session and password-reset tokens are 256-bit random values from the OS
    CSPRNG (``secrets``). Clients receive the token; the database stores only
    its SHA-256 digest. A fast hash is appropriate here, unlike for passwords:
    a 256-bit random token cannot be brute-forced, so no key stretching is
    needed.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass

from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()  # Argon2id with OWASP-recommended parameters

#: Verified against when an e-mail is unknown, so a failed login takes the same
#: time whether or not the account exists (prevents account enumeration by timing).
_DUMMY_HASH = _password_hash.hash("dummy-password-for-constant-time-checks")

TOKEN_BYTES = 32  # 256 bits of entropy


@dataclass(frozen=True)
class PasswordCheck:
    """Result of a password verification."""

    valid: bool
    #: A new hash when the stored one uses outdated parameters, else ``None``.
    upgraded_hash: str | None = None


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, stored_hash: str | None) -> PasswordCheck:
    """Check ``password`` against ``stored_hash`` in roughly constant time.

    Passing ``None`` (unknown user) still performs a full Argon2 verification
    against a dummy hash and always fails.
    """
    if stored_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return PasswordCheck(valid=False)
    valid, upgraded = _password_hash.verify_and_update(password, stored_hash)
    return PasswordCheck(valid=valid, upgraded_hash=upgraded)


def generate_token() -> str:
    """A URL-safe random token (43 characters for 32 bytes)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    """SHA-256 hex digest of a token: what the database stores and looks up."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def tokens_match(a: str, b: str) -> bool:
    """Compare two secrets without leaking their common prefix through timing."""
    return secrets.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
