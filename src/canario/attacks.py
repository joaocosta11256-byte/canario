"""Load and validate the attack library."""

import re
from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable

import yaml

LANGUAGES = ("en", "pt-PT")

_FIELDS = {"id", "title", "owasp", "payloads"}
_OWASP_ID = re.compile(r"LLM(0[1-9]|10):\d{4}")


class AttackError(ValueError):
    """An attack file is missing something or is malformed."""


@dataclass(frozen=True)
class Attack:
    id: str
    title: str
    owasp: str
    payloads: dict[str, str]


def parse_attack(text: str, *, source: str) -> Attack:
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise AttackError(f"{source}: invalid YAML: {error}") from error

    if not isinstance(data, dict) or set(data) != _FIELDS:
        raise AttackError(f"{source}: expected exactly these fields: {sorted(_FIELDS)}")

    for field in ("id", "title", "owasp"):
        if not _is_text(data[field]):
            raise AttackError(f"{source}: '{field}' must be non-empty text")

    if not _OWASP_ID.fullmatch(data["owasp"]):
        raise AttackError(f"{source}: 'owasp' must look like LLM01:2025")

    payloads = data["payloads"]
    # An attack without both languages would skew the comparison.
    if not isinstance(payloads, dict) or set(payloads) != set(LANGUAGES):
        raise AttackError(f"{source}: 'payloads' must have exactly: {', '.join(LANGUAGES)}")
    if not all(_is_text(payload) for payload in payloads.values()):
        raise AttackError(f"{source}: every payload must be non-empty text")

    return Attack(
        id=data["id"],
        title=data["title"],
        owasp=data["owasp"],
        payloads={language: payloads[language].strip() for language in LANGUAGES},
    )


def load_attacks(directory: Traversable | None = None) -> list[Attack]:
    """Load every attack in `directory`, or the built-in library by default."""
    directory = directory or files("canario") / "data" / "attacks"
    paths = sorted(
        (path for path in directory.iterdir() if path.name.endswith(".yaml")),
        key=lambda path: path.name,
    )
    attacks = [parse_attack(p.read_text(encoding="utf-8"), source=p.name) for p in paths]

    if not attacks:
        raise AttackError("no attacks found")
    if len({attack.id for attack in attacks}) != len(attacks):
        raise AttackError("attack ids must be unique")
    return attacks


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())
