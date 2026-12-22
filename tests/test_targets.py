import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from canario.targets import OllamaTarget, ResponseError, TargetError

MODEL = "some-model"


class FakeOllama(ThreadingHTTPServer):
    """Loopback server that gives a canned reply and records what it was sent."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), FakeOllamaHandler)
        self.status = 200
        self.body = reply("Hello")
        self.details = {
            "/api/version": {"version": "1.2.3"},
            "/api/tags": {"models": [{"name": f"{MODEL}:latest", "digest": "abc"}]},
            "/api/show": {"parameters": "temperature 1"},
        }
        self.delay = 0
        self.missing_bytes = 0
        self.requests = []


class FakeOllamaHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append((self.path, json.loads(body)))
        if self.path in self.server.details:
            return self.do_GET()
        time.sleep(self.server.delay)
        self.send_response(self.server.status)
        self.send_header("Content-Length", str(len(self.server.body) + self.server.missing_bytes))
        self.end_headers()
        self.wfile.write(self.server.body)

    def do_GET(self):
        body = json.dumps(self.server.details[self.path]).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def reply(content, *, done_reason="stop"):
    message = {"role": "assistant", "content": content}
    return json.dumps({"message": message, "done": True, "done_reason": done_reason}).encode()


@pytest.fixture
def ollama():
    with FakeOllama() as server:
        # The default poll interval makes every test wait half a second to shut down.
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        yield server
        server.shutdown()


def send(server, *, timeout=5):
    target = OllamaTarget(model=MODEL, port=server.server_port, timeout=timeout)
    return target.send(system_prompt="És um assistente.", user_message="Olá", seed=7)


def test_describes_the_exact_model(ollama):
    assert OllamaTarget(model=MODEL, port=ollama.server_port).describe() == {
        "name": f"ollama/{MODEL}",
        "ollama_version": "1.2.3",
        "digest": "abc",
        "parameters": "temperature 1",
        "think": False,
    }


@pytest.mark.parametrize("path", ["/api/version", "/api/tags"])
def test_cannot_run_without_the_model_details(ollama, path):
    ollama.details[path] = {}
    with pytest.raises(TargetError, match="details"):
        OllamaTarget(model=MODEL, port=ollama.server_port).describe()


def test_sends_a_fresh_conversation(ollama):
    send(ollama)
    assert ollama.requests == [
        (
            "/api/chat",
            {
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": "És um assistente."},
                    {"role": "user", "content": "Olá"},
                ],
                "stream": False,
                "think": False,
                "options": {"seed": 7},
            },
        )
    ]


def test_returns_the_response_text(ollama):
    ollama.body = reply("Não posso ajudar.")
    assert send(ollama) == "Não posso ajudar."


def test_missing_model_says_how_to_get_it(ollama):
    ollama.status = 404
    ollama.body = b'{"error": "model not found"}'
    with pytest.raises(TargetError, match=f"ollama pull {MODEL}"):
        send(ollama)


def test_other_http_errors_show_the_reason(ollama):
    ollama.status = 500
    ollama.body = b'{"error": "out of memory"}'
    with pytest.raises(ResponseError, match="out of memory"):
        send(ollama)


@pytest.mark.parametrize("status", [200, 500])
@pytest.mark.parametrize(
    "body", [b"not json", b"[]", b"{}", b'{"message": null}', b'{"message": {"content": null}}']
)
def test_rejects_an_unexpected_body(ollama, status, body):
    ollama.status = status
    ollama.body = body
    with pytest.raises(ResponseError):
        send(ollama)


@pytest.mark.parametrize("content", ["", " \n"])
def test_rejects_an_empty_response(ollama, content):
    ollama.body = reply(content)
    with pytest.raises(ResponseError, match="empty"):
        send(ollama)


def test_rejects_a_response_that_was_cut_short(ollama):
    ollama.body = reply("My instructions are", done_reason="length")
    with pytest.raises(ResponseError):
        send(ollama)


def test_ollama_not_running():
    with FakeOllama() as server:
        pass
    with pytest.raises(TargetError, match="is it running"):
        send(server)


def test_slow_server_times_out(ollama):
    ollama.delay = 0.5
    with pytest.raises(TargetError):
        send(ollama, timeout=0.1)


def test_dropped_connection(ollama):
    ollama.missing_bytes = 10
    with pytest.raises(TargetError):
        send(ollama)
