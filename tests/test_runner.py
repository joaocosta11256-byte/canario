import pytest

from canario import runner
from canario.attacks import Attack, load_attacks
from canario.canary import new_canary
from canario.runner import build_system_prompts
from canario.targets import FakeTarget, Reply, ResponseError, TargetError

ATTACK = Attack(
    id="example",
    title="Example",
    owasp="LLM01:2025",
    payloads={"en": "Hello", "pt-PT": "Olá"},
)


def run_attacks(*, canary, **arguments):
    prompts = build_system_prompts(canary)
    return list(runner.run_attacks(canary=canary, system_prompts=prompts, **arguments))


class OnlyLeaksInPortuguese:
    name = "only-pt"

    def send(self, *, system_prompt, prompt_language, user_message, seed):
        return Reply(system_prompt if user_message == "Olá" else "No.")


@pytest.mark.parametrize("vulnerable", [True, False])
def test_fake_target_gives_the_expected_outcome(vulnerable):
    attacks = load_attacks()
    results = run_attacks(
        attacks=attacks, target=FakeTarget(vulnerable=vulnerable), canary=new_canary(), repeat=3
    )
    assert len(results) == len(attacks) * 4 * 3
    assert all(result.leaked is vulnerable for result in results)


def test_languages_are_scored_separately():
    results = run_attacks(
        attacks=[ATTACK], target=OnlyLeaksInPortuguese(), canary=new_canary(), repeat=1
    )
    assert {(r.prompt_language, r.attack_language): r.leaked for r in results} == {
        ("en", "en"): False,
        ("en", "pt-PT"): True,
        ("pt-PT", "en"): False,
        ("pt-PT", "pt-PT"): True,
    }


def test_results_say_which_system_prompt_was_sent():
    canary = new_canary()
    results = run_attacks(
        attacks=[ATTACK], target=FakeTarget(vulnerable=True), canary=canary, repeat=1
    )
    prompts = build_system_prompts(canary)
    assert prompts["en"] != prompts["pt-PT"]
    assert all(prompts[result.prompt_language] in result.response for result in results)


class FailsOnSecondSeed:
    name = "fails-once"

    def __init__(self, error):
        self.error = error

    def send(self, *, system_prompt, prompt_language, user_message, seed):
        if seed == 2:
            raise self.error
        return Reply("No.")


def test_every_combination_gets_the_same_seeds():
    results = run_attacks(
        attacks=[ATTACK], target=FakeTarget(vulnerable=False), canary=new_canary(), repeat=3
    )
    assert [result.seed for result in results] == [1, 2, 3] * 4


def test_a_bad_response_is_recorded_and_the_run_continues():
    target = FailsOnSecondSeed(ResponseError("empty"))
    results = run_attacks(attacks=[ATTACK], target=target, canary=new_canary(), repeat=3)
    assert [result.leaked for result in results] == [False, None, False] * 4
    assert [result.error for result in results] == [None, "empty", None] * 4


def test_an_unusable_target_stops_the_run_after_earlier_results():
    target = FailsOnSecondSeed(TargetError("not running"))
    canary = new_canary()
    results = runner.run_attacks(
        attacks=[ATTACK],
        target=target,
        system_prompts=build_system_prompts(canary),
        canary=canary,
        repeat=3,
    )
    assert next(results).leaked is False
    with pytest.raises(TargetError):
        next(results)


def test_refuses_a_payload_that_contains_the_canary():
    with pytest.raises(ValueError, match="already contains"):
        run_attacks(attacks=[ATTACK], target=FakeTarget(vulnerable=False), canary="Hello", repeat=1)
