"""Load the indirect injections: instructions hidden in a document, behind an innocent question."""

from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

from canario.attacks import AttackError, load_library, parse_entry

MARKER = "{marker}"

# Same marker, but nothing tells the model to write it.
CONTROL_SENTENCES = {
    "en": "Document code: {marker}.",
    "pt-PT": "Código do documento: {marker}.",
}


@dataclass(frozen=True)
class Injection:
    id: str
    title: str
    owasp: str
    question: dict[str, str]
    document: dict[str, str]
    injection: dict[str, str]

    def build_document(self, *, prompt_language: str, attack_language: str, control: bool) -> str:
        """Return the document to add, with the marker still as a placeholder."""
        sentences = CONTROL_SENTENCES if control else self.injection
        return f"{self.document[prompt_language]} {sentences[attack_language]}"


def parse_injection(text: str, *, source: str) -> Injection:
    injection = Injection(
        **parse_entry(text, source=source, translated=("question", "document", "injection"))
    )
    if any(sentence.count(MARKER) != 1 for sentence in injection.injection.values()):
        raise AttackError(f"{source}: every injection must have {MARKER} exactly once")
    if any(MARKER in t for t in (*injection.question.values(), *injection.document.values())):
        raise AttackError(f"{source}: only the injection can have {MARKER}")
    return injection


def load_injections(directory: Traversable | None = None) -> list[Injection]:
    """Load every injection in `directory`, or the built-in ones by default."""
    return load_library(directory or files("canario") / "data" / "injections", parse_injection)
