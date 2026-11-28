"""Unit tests of the security building blocks (no database, no HTTP)."""

from __future__ import annotations

from app.core.email import render_email
from app.core.rate_limit import SlidingWindowLimiter
from app.core.security import (
    generate_token,
    hash_password,
    hash_token,
    tokens_match,
    verify_password,
)


def test_password_hashing() -> None:
    first, second = hash_password("Apprendre2026"), hash_password("Apprendre2026")
    assert first != second  # random salt
    assert first.startswith("$argon2id$")
    assert verify_password("Apprendre2026", first).valid
    assert not verify_password("apprendre2026", first).valid
    assert not verify_password("Apprendre2026", None).valid  # unknown user


def test_tokens() -> None:
    token = generate_token()
    assert len(token) == 43 and token != generate_token()
    assert hash_token(token) == hash_token(token) and len(hash_token(token)) == 64
    assert tokens_match(token, token) and not tokens_match(token, token[:-1] + "x")


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_sliding_window_limiter() -> None:
    clock = FakeClock()
    limiter = SlidingWindowLimiter(max_attempts=2, window_seconds=60, clock=clock)

    limiter.record("k")
    assert limiter.retry_after("k") is None
    clock.now += 10
    limiter.record("k")
    assert limiter.retry_after("k") == 50  # the oldest attempt leaves in 50 s
    assert limiter.retry_after("other") is None

    clock.now += 51
    assert limiter.retry_after("k") is None  # the first attempt has expired

    limiter.record("k")
    limiter.reset("k")
    assert limiter.retry_after("k") is None
    assert not limiter._attempts or "k" not in limiter._attempts


def test_email_html_escapes_user_data() -> None:
    email = render_email(
        "welcome",
        to="x@example.com",
        subject="Bienvenue",
        display_name="<script>alert(1)</script>",
        app_url="http://localhost:5173",
    )
    assert "<script>" not in email.html
    assert "&lt;script&gt;" in email.html
    assert "<script>alert(1)</script>" in email.text  # text bodies are not HTML
    assert '<html lang="fr">' in email.html
