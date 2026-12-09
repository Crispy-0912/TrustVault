"""Cryptographic token generation, hashing, and constant-time comparison."""

import hashlib
import hmac
import secrets


def generate_session_token() -> str:
    """Generate a 256-bit URL-safe random session token."""
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    """Generate a 256-bit URL-safe random CSRF token."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_compare(val_a: str, val_b: str) -> bool:
    """Compare two secret strings in constant time to prevent timing attacks."""
    if not val_a or not val_b:
        return False
    return hmac.compare_digest(val_a.encode("utf-8"), val_b.encode("utf-8"))
