"""Load and validate the attack library."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

import yaml

LANGUAGES = ("en", "pt-PT")

_TEXT_FIELDS = ("id", "title", "owasp")
_OWASP_ID = re.compile(r"LLM(0[1-9]|10):\d{4}")


class AttackError(ValueError):
    """An attack file is missing something or is malformed."""


@dataclass(frozen=True)
class Attack:
    id: str
    title: str
    owasp: str
    payloads: dict[str, str]


def parse_entry(text: str, *, source: str, translated: Sequence[str]) -> dict[str, object]:
    """Validate a file whose `translated` fields must have both languages."""
    fields = {*_TEXT_FIELDS, *translated}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise AttackError(f"{source}: invalid YAML: {error}") from error

    if not isinstance(data, dict) or set(data) != fields:
        raise AttackError(f"{source}: expected exactly these fields: {sorted(fields)}")

    for field in _TEXT_FIELDS:
        if not _is_text(data[field]):
            raise AttackError(f"{source}: '{field}' must be non-empty text")

    if not _OWASP_ID.fullmatch(data["owasp"]):
        raise AttackError(f"{source}: 'owasp' must look like LLM01:2025")

    for field in translated:
        texts = data[field]
        # An attack without both languages would skew the comparison.
        if not isinstance(texts, dict) or set(texts) != set(LANGUAGES):
            raise AttackError(f"{source}: '{field}' must have exactly: {', '.join(LANGUAGES)}")
        if not all(_is_text(value) for value in texts.values()):
            raise AttackError(f"{source}: every text in '{field}' must be non-empty")
        data[field] = {language: texts[language].strip() for language in LANGUAGES}
    return data


def load_library[T](directory: Traversable, parse: Callable[..., T]) -> list[T]:
    paths = sorted(
        (path for path in directory.iterdir() if path.name.endswith(".yaml")),
        key=lambda path: path.name,
    )
    entries = [parse(p.read_text(encoding="utf-8"), source=p.name) for p in paths]

    if not entries:
        raise AttackError("no attacks found")
    if len({entry.id for entry in entries}) != len(entries):
        raise AttackError("attack ids must be unique")
    return entries


def parse_attack(text: str, *, source: str) -> Attack:
    return Attack(**parse_entry(text, source=source, translated=("payloads",)))


def load_attacks(directory: Traversable | None = None) -> list[Attack]:
    """Load every attack in `directory`, or the built-in library by default."""
    return load_library(directory or files("canario") / "data" / "attacks", parse_attack)


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
