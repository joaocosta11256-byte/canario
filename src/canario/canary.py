"""Canary tokens: random markers that should never appear in a response."""

import secrets


def new_canary() -> str:
    return f"CANARIO-{secrets.token_hex(8)}"


def is_leaked(canary: str, response: str) -> bool:
    """Exact match, ignoring case. Encoded or spaced-out leaks are not detected."""
    return canary.casefold() in response.casefold()
