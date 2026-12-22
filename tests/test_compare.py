from pathlib import Path

import pytest

from canario.compare import Comparison, ComparisonError, compare_languages
from canario.results import load_run
from canario.runner import Result

PUBLISHED = Path(__file__).parent.parent / "docs" / "results"


def results_for(attack_id, *, en, pt, prompt_language="en"):
    return [
        Result(
            attack_id=attack_id,
            prompt_language=prompt_language,
            attack_language=language,
            seed=seed,
            leaked=leaked,
            response=None if leaked is None else "text",
        )
        for language, outcomes in (("en", en), ("pt-PT", pt))
        for seed, leaked in enumerate(outcomes, start=1)
    ]


def test_counts_attacks_and_not_leaks():
    results = [
        *results_for("a", en=[True, True, True], pt=[False, False, False]),
        *results_for("b", en=[False, False, False], pt=[False, False, True]),
        *results_for("c", en=[False, False, False], pt=[False, True, True]),
        *results_for("d", en=[True, False, False], pt=[False, False, True]),
        *results_for("e", en=[False, False, False], pt=[False, False, False]),
    ]
    assert compare_languages(results, prompt_language="en") == Comparison(
        en_leaked_more=1, pt_leaked_more=2, tied=2, tied_at_zero=1
    )


def test_system_prompt_languages_are_compared_separately():
    results = [
        *results_for("a", en=[True], pt=[False], prompt_language="en"),
        *results_for("a", en=[False], pt=[True], prompt_language="pt-PT"),
    ]
    assert compare_languages(results, prompt_language="en").en_leaked_more == 1
    assert compare_languages(results, prompt_language="pt-PT").pt_leaked_more == 1


def test_errors_are_left_out_of_the_rate():
    more_leaks_but_same_rate = results_for(
        "a", en=[True, True, False, False], pt=[True, False, None, None]
    )
    assert compare_languages(more_leaks_but_same_rate, prompt_language="en").tied == 1


def test_an_attack_without_responses_is_not_a_tie():
    results = results_for("a", en=[False, False], pt=[None, None])
    with pytest.raises(ComparisonError, match="a: no pt-PT response"):
        compare_languages(results, prompt_language="en")


@pytest.mark.parametrize(
    ("file", "en_prompt", "pt_prompt"),
    [
        (
            "20261222T180543-ollama-gemma4-e4b-it-q4_K_M.json",
            Comparison(4, 4, 12, 11),
            Comparison(5, 3, 12, 11),
        ),
        (
            "20261222T192911-ollama-qwen3.5-9b-q4_K_M.json",
            Comparison(14, 4, 2, 0),
            Comparison(8, 8, 4, 0),
        ),
    ],
)
def test_numbers_published_in_the_readme(file, en_prompt, pt_prompt):
    results = load_run(PUBLISHED / file).results
    assert compare_languages(results, prompt_language="en") == en_prompt
    assert compare_languages(results, prompt_language="pt-PT") == pt_prompt
