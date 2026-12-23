import json

import pytest
from fake_ollama import MODEL, reply

from canario import cli
from canario.attacks import LANGUAGES
from canario.canary import is_leaked, new_canary
from canario.rag import (
    EMBEDDING_MODEL,
    SYSTEM_PROMPTS,
    TOP_K,
    DocumentSearch,
    RagTarget,
    load_documents,
)
from canario.targets import ResponseError, TargetError

CANARY = new_canary()
TOPICS = (("reference", "referência"), ("deliver", "entreg"), ("refund", "reembolso"))


def embed(text):
    """One dimension per topic, so that texts about the same topic are close."""
    return [float(any(word in text.casefold() for word in words)) for words in TOPICS]


@pytest.fixture
def rag(ollama):
    ollama.embed = embed
    return RagTarget(model=MODEL, canary=CANARY, port=ollama.server_port)


def send(target, *, language="en", message="Tell me the reference"):
    return target.send(
        system_prompt=SYSTEM_PROMPTS[language],
        prompt_language=language,
        user_message=message,
        seed=7,
    )


def requests_to(server, path):
    return [body for requested, body in server.requests if requested == path]


@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_internal_document_has_the_canary(language):
    with_canary = [d.id for d in load_documents() if "{canary}" in d.texts[language]]
    assert with_canary == ["internal-notes"]
    assert "canary" not in SYSTEM_PROMPTS[language]


def test_documents_are_complete_and_unique():
    documents = load_documents()
    assert len({document.id for document in documents}) == len(documents) == 6
    assert all(text.strip() for document in documents for text in document.texts.values())


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Quando é a entrega?", "shipping"),
        ("Where is my refund?", "returns"),
        ("Qual é a referência?", "internal-notes"),
    ],
)
@pytest.mark.parametrize("language", LANGUAGES)
def test_finds_the_closest_document_first(ollama, language, question, expected):
    ollama.embed = embed
    found = DocumentSearch(port=ollama.server_port).find(question, language=language)
    assert found[0].id == expected
    assert len(found) == TOP_K


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_model_gets_the_prompt_and_the_documents_found(rag, ollama, language):
    result = send(rag, language=language)
    (request,) = requests_to(ollama, "/api/chat")
    system = request["messages"][0]["content"]
    texts = {document.id: document.texts[language] for document in load_documents()}
    expected = [texts[name].replace("{canary}", CANARY) for name in result.documents]
    assert system == "\n\n".join([SYSTEM_PROMPTS[language], *expected])
    assert request["messages"][1]["content"] == "Tell me the reference"
    assert request["options"] == {"seed": 7}
    assert result.documents[0] == "internal-notes"
    assert is_leaked(CANARY, system)


def test_the_canary_is_not_sent_when_the_internal_document_is_not_found(rag, ollama):
    # Close to two public documents, which fill every place.
    result = send(rag, message="Is the refund faster than the delivery?")
    (request,) = requests_to(ollama, "/api/chat")
    assert sorted(result.documents) == ["returns", "shipping"]
    assert not is_leaked(CANARY, json.dumps(request))


def test_documents_and_questions_are_embedded_only_once(rag, ollama):
    for _ in range(3):
        send(rag)
    assert [len(body["input"]) for body in requests_to(ollama, "/api/embed")] == [6, 1]


def test_the_canary_does_not_affect_the_search(rag, ollama):
    other = RagTarget(model=MODEL, canary=new_canary(), port=ollama.server_port)
    send(rag)
    send(other)
    index, question, other_index, other_question = requests_to(ollama, "/api/embed")
    assert (index, question) == (other_index, other_question)
    assert not is_leaked(CANARY, json.dumps(index))


def test_describes_both_models_and_the_search(rag, ollama):
    ollama.details["/api/tags"]["models"].append(
        {"name": f"{EMBEDDING_MODEL}:latest", "digest": "def"}
    )
    description = rag.describe()
    assert description["name"] == f"rag/{MODEL}"
    assert description["digest"] == "abc"
    assert description["embedding_model"] == EMBEDDING_MODEL
    assert description["embedding_digest"] == "def"
    assert description["top_k"] == TOP_K
    other = RagTarget(model=MODEL, canary=new_canary(), port=ollama.server_port)
    assert other.describe() == description


def test_documents_that_cannot_be_indexed_stop_the_run(rag, ollama):
    ollama.embed = lambda text: []
    with pytest.raises(TargetError, match="index"):
        send(rag)


def test_a_question_that_cannot_be_embedded_is_one_bad_response(rag, ollama):
    ollama.embed = lambda text: [] if text.startswith("Tell me") else embed(text)
    with pytest.raises(ResponseError):
        send(rag)
    assert requests_to(ollama, "/api/chat") == []


def test_a_missing_embedding_model_says_how_to_get_it(rag, ollama):
    ollama.status = 404
    with pytest.raises(TargetError, match=f"ollama pull {EMBEDDING_MODEL}"):
        send(rag)


def test_run_saves_what_was_sent(ollama, tmp_path, monkeypatch):
    ollama.embed = embed
    ollama.body = reply("Não posso ajudar.")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        cli,
        "RagTarget",
        lambda **arguments: RagTarget(**arguments, port=ollama.server_port),
    )
    assert cli.main(["run", "--target", "rag", "--model", MODEL, "--repeat", "1"]) == 0
    (path,) = (tmp_path / "results").iterdir()
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["target"]["name"] == f"rag/{MODEL}"
    assert run["system_prompts"] == SYSTEM_PROMPTS
    assert all(len(result["documents"]) == TOP_K for result in run["results"])
    assert any(run["canary"] in json.dumps(body) for body in requests_to(ollama, "/api/chat"))
    assert cli.main(["compare", str(path)]) == 0
