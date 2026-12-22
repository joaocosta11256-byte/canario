"""Systems that can be attacked."""

import http.client
import json
from typing import Protocol


class TargetError(Exception):
    """The target gave no response that can be scored."""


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


class OllamaTarget:
    """A local model served by Ollama."""

    # Not "localhost": Ollama listens on IPv4 and Windows may try IPv6 first.
    # The timeout is long because the first request also loads the model.
    def __init__(
        self, *, model: str, host: str = "127.0.0.1", port: int = 11434, timeout: float = 300
    ) -> None:
        self.name = f"ollama/{model}"
        self._model = model
        self._host = host
        self._port = port
        self._timeout = timeout

    def send(self, *, system_prompt: str, user_message: str) -> str:
        status, body = self._post(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "stream": False,
                "think": False,
            }
        )
        if status == 404:
            raise TargetError(f"model not found, try: ollama pull {self._model}")

        try:
            data = json.loads(body)
            if status != 200:
                raise TargetError(f"Ollama returned HTTP {status}: {data['error']}")
            content = data["message"]["content"]
            done_reason = data["done_reason"]
        except (ValueError, KeyError, TypeError) as error:
            raise TargetError(f"unexpected response from Ollama (HTTP {status})") from error

        # Scoring these would count a failure as a safe response.
        if not isinstance(content, str) or not content.strip():
            raise TargetError("Ollama returned an empty response")
        if done_reason != "stop":
            raise TargetError(f"Ollama returned an incomplete response ({done_reason})")
        return content

    def _post(self, payload: dict[str, object]) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)
        try:
            connection.request(
                "POST",
                "/api/chat",
                body=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            return response.status, response.read()
        except (OSError, http.client.HTTPException) as error:
            raise TargetError(
                f"no response from Ollama at {self._host}:{self._port}, is it running? ({error})"
            ) from error
        finally:
            connection.close()
