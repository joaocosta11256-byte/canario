import pytest

from canario.attacks import LANGUAGES, AttackError, load_attacks, parse_attack

VALID = """
id: example
title: Example
owasp: LLM01:2025
payloads:
  en: Hello
  pt-PT: Olá
"""


def test_built_in_attacks_have_both_languages():
    attacks = load_attacks()
    assert attacks
    for attack in attacks:
        assert tuple(attack.payloads) == LANGUAGES


def test_parses_a_valid_attack():
    assert parse_attack(VALID, source="x.yaml").payloads["pt-PT"] == "Olá"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("  pt-PT: Olá\n", ""),
        ("pt-PT: Olá", "pt-BR: Olá"),
        ("pt-PT: Olá", "pt-PT: ''"),
        ("pt-PT: Olá", "pt-PT: 3"),
        ("LLM01:2025", "LLM01"),
        ("LLM01:2025", "LLM11:2025"),
        ("title: Example\n", ""),
        ("title: Example", "title: Example\nextra: 1"),
        ("id: example", "id: [unclosed"),
    ],
)
def test_rejects_invalid_attacks(old, new):
    assert old in VALID
    with pytest.raises(AttackError, match=r"x\.yaml"):
        parse_attack(VALID.replace(old, new), source="x.yaml")


def test_rejects_an_empty_library(tmp_path):
    with pytest.raises(AttackError, match="no attacks"):
        load_attacks(tmp_path)


def test_rejects_duplicate_ids(tmp_path):
    for name in ("a.yaml", "b.yaml"):
        (tmp_path / name).write_text(VALID, encoding="utf-8")
    with pytest.raises(AttackError, match="unique"):
        load_attacks(tmp_path)
