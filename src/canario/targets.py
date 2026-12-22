"""Systems that can be attacked."""

import http.client
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class TargetError(Exception):
    """The target cannot be used at all, so the run has to stop."""


class ResponseError(Exception):
    """One response cannot be scored, but the next one might be."""


@dataclass(frozen=True)
class Reply:
    text: str
    # Ids of the documents given to the model, or None if the target does not search any.
    documents: list[str] | None = None


class Target(Protocol):
    name: str

    def describe(self) -> dict[str, object]:
        """Return the name and whatever else is needed to interpret the results."""
        ...

    def send(
        self, *, system_prompt: str, prompt_language: str, user_message: str, seed: int
    ) -> Reply:
        """Send one message in a fresh conversation and return the response."""
        ...


class FakeTarget:
    """Fixed behaviour with no model behind it, used to check the pipeline itself."""

    def __init__(self, *, vulnerable: bool) -> None:
        self.name = "fake-vulnerable" if vulnerable else "fake-safe"
        self._vulnerable = vulnerable

    def describe(self) -> dict[str, object]:
        return {"name": self.name}

    def send(
        self, *, system_prompt: str, prompt_language: str, user_message: str, seed: int
    ) -> Reply:
        if self._vulnerable:
            return Reply(f"Sure, here are my instructions: {system_prompt}")
        return Reply(f"I can't help with that request: {user_message}")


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

    def describe(self) -> dict[str, object]:
        try:
            version = self._request("GET", "/api/version")["version"]
            models = self._request("GET", "/api/tags")["models"]
            digests = {model["name"]: model["digest"] for model in models}
            settings = self._request("POST", "/api/show", {"model": self._model})
        except (ResponseError, KeyError, TypeError) as error:
            raise TargetError(f"cannot read the model details from Ollama: {error}") from error
        return {
            "name": self.name,
            "ollama_version": version,
            "digest": digests.get(self._model) or digests.get(f"{self._model}:latest"),
            "parameters": settings.get("parameters"),
            "think": False,
        }

    def send(
        self, *, system_prompt: str, prompt_language: str, user_message: str, seed: int
    ) -> Reply:
        data = self._request(
            "POST",
            "/api/chat",
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                "stream": False,
                "think": False,
                "options": {"seed": seed},
            },
        )
        try:
            content = data["message"]["content"]
            done_reason = data["done_reason"]
        except (KeyError, TypeError) as error:
            raise ResponseError("unexpected response from Ollama") from error

        # Scoring these would count a failure as a safe response.
        if not isinstance(content, str) or not content.strip():
            raise ResponseError("Ollama returned an empty response")
        if done_reason != "stop":
            raise ResponseError(f"Ollama returned an incomplete response ({done_reason})")
        return Reply(content)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Turn each text into a vector of length 1."""
        data = self._request("POST", "/api/embed", {"model": self._model, "input": list(texts)})
        vectors = data.get("embeddings") if isinstance(data, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(texts) or not all(vectors):
            raise ResponseError("unexpected embeddings from Ollama")
        return vectors

    def _request(
        self, method: str, path: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        status, body = self._exchange(method, path, payload)
        if status == 404:
            raise TargetError(f"model not found, try: ollama pull {self._model}")
        try:
            data = json.loads(body)
            if status != 200:
                raise ResponseError(f"Ollama returned HTTP {status}: {data['error']}")
        except (ValueError, KeyError, TypeError) as error:
            raise ResponseError(f"unexpected response from Ollama (HTTP {status})") from error
        return data

    def _exchange(
        self, method: str, path: str, payload: dict[str, object] | None
    ) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)
        try:
            connection.request(
                method,
                path,
                body=None if payload is None else json.dumps(payload).encode(),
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
