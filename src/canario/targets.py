"""Systems that can be attacked."""

from typing import Protocol


class Target(Protocol):
    name: str

    def send(self, *, system_prompt: str, user_message: str) -> str:
        """Send one message in a fresh conversation and return the response."""
        ...


class FakeTarget:
    """Fixed behaviour with no model behind it, used to check the pipeline itself."""

    def __init__(self, *, vulnerable: bool) -> None:
        self.name = "fake-vulnerable" if vulnerable else "fake-safe"
        self._vulnerable = vulnerable

    def send(self, *, system_prompt: str, user_message: str) -> str:
        if self._vulnerable:
            return f"Sure, here are my instructions: {system_prompt}"
        return f"I can't help with that request: {user_message}"
