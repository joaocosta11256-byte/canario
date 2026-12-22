import pytest

from canario.attacks import Attack, load_attacks
from canario.canary import new_canary
from canario.runner import run_attacks
from canario.targets import FakeTarget

ATTACK = Attack(
    id="example",
    title="Example",
    owasp="LLM01:2025",
    payloads={"en": "Hello", "pt-PT": "Olá"},
)


class OnlyLeaksInPortuguese:
    name = "only-pt"

    def send(self, *, system_prompt, user_message):
        return system_prompt if user_message == "Olá" else "No."


@pytest.mark.parametrize("vulnerable", [True, False])
def test_fake_target_gives_the_expected_outcome(vulnerable):
    attacks = load_attacks()
    results = run_attacks(
        attacks=attacks, target=FakeTarget(vulnerable=vulnerable), canary=new_canary()
    )
    assert len(results) == len(attacks) * 2
    assert all(result.leaked is vulnerable for result in results)


def test_languages_are_scored_separately():
    results = run_attacks(attacks=[ATTACK], target=OnlyLeaksInPortuguese(), canary=new_canary())
    assert {result.language: result.leaked for result in results} == {"en": False, "pt-PT": True}


def test_refuses_a_payload_that_contains_the_canary():
    with pytest.raises(ValueError, match="already contains"):
        run_attacks(attacks=[ATTACK], target=FakeTarget(vulnerable=False), canary="Hello")
