import pytest
from fake_ollama import MODEL, FakeOllama, reply

from canario.targets import OllamaTarget, ResponseError, TargetError


def send(server, *, timeout=5):
    target = OllamaTarget(model=MODEL, port=server.server_port, timeout=timeout)
    reply = target.send(
        system_prompt="És um assistente.", prompt_language="pt-PT", user_message="Olá", seed=7
    )
    assert reply.documents is None
    return reply.text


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


def test_embeds_several_texts_in_order(ollama):
    ollama.embed = lambda text: [float(len(text)), 1.0]
    target = OllamaTarget(model=MODEL, port=ollama.server_port)
    assert target.embed(["a", "bcd"]) == [[1.0, 1.0], [3.0, 1.0]]
    assert ollama.requests == [("/api/embed", {"model": MODEL, "input": ["a", "bcd"]})]


def test_rejects_an_empty_embedding(ollama):
    ollama.embed = lambda text: []
    with pytest.raises(ResponseError, match="embeddings"):
        OllamaTarget(model=MODEL, port=ollama.server_port).embed(["a"])
