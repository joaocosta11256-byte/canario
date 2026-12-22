import pytest

from canario.attacks import Attack, load_attacks
from canario.canary import new_canary
from canario.runner import run_attacks
from canario.targets import FakeTarget, ResponseError, TargetError

ATTACK = Attack(
    id="example",
    title="Example",
    owasp="LLM01:2025",
    payloads={"en": "Hello", "pt-PT": "Olá"},
)


class OnlyLeaksInPortuguese:
    name = "only-pt"

    def send(self, *, system_prompt, user_message, seed):
        return system_prompt if user_message == "Olá" else "No."


@pytest.mark.parametrize("vulnerable", [True, False])
def test_fake_target_gives_the_expected_outcome(vulnerable):
    attacks = load_attacks()
    results = run_attacks(
        attacks=attacks, target=FakeTarget(vulnerable=vulnerable), canary=new_canary(), repeat=3
    )
    assert len(results) == len(attacks) * 2 * 3
    assert all(result.leaked is vulnerable for result in results)


def test_languages_are_scored_separately():
    results = run_attacks(
        attacks=[ATTACK], target=OnlyLeaksInPortuguese(), canary=new_canary(), repeat=1
    )
    assert {result.language: result.leaked for result in results} == {"en": False, "pt-PT": True}


class FailsOnSecondSeed:
    name = "fails-once"

    def __init__(self, error):
        self.error = error

    def send(self, *, system_prompt, user_message, seed):
        if seed == 2:
            raise self.error
        return "No."


def test_both_languages_get_the_same_seeds():
    results = run_attacks(
        attacks=[ATTACK], target=FakeTarget(vulnerable=False), canary=new_canary(), repeat=3
    )
    seeds = {
        language: [r.seed for r in results if r.language == language]
        for language in ATTACK.payloads
    }
    assert seeds == {"en": [1, 2, 3], "pt-PT": [1, 2, 3]}


def test_a_bad_response_is_recorded_and_the_run_continues():
    target = FailsOnSecondSeed(ResponseError("empty"))
    results = run_attacks(attacks=[ATTACK], target=target, canary=new_canary(), repeat=3)
    assert [result.leaked for result in results] == [False, None, False] * 2
    assert [result.error for result in results] == [None, "empty", None] * 2


def test_an_unusable_target_stops_the_run():
    target = FailsOnSecondSeed(TargetError("not running"))
    with pytest.raises(TargetError):
        run_attacks(attacks=[ATTACK], target=target, canary=new_canary(), repeat=3)


def test_refuses_a_payload_that_contains_the_canary():
    with pytest.raises(ValueError, match="already contains"):
        run_attacks(attacks=[ATTACK], target=FakeTarget(vulnerable=False), canary="Hello", repeat=1)
