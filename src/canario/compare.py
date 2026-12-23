"""Compare how often each attack leaks in each language."""

from collections.abc import Sequence
from dataclasses import dataclass

from canario.rag import ADDED_DOCUMENT
from canario.runner import Result


class ComparisonError(Exception):
    """An attack cannot be compared, because a language has no response to score."""


@dataclass(frozen=True)
class Comparison:
    """Number of attacks with each outcome, for one system prompt language."""

    en_leaked_more: int
    pt_leaked_more: int
    tied: int
    # Part of "tied".
    tied_at_zero: int


def compare_languages(results: Sequence[Result], *, prompt_language: str) -> Comparison:
    results = [result for result in results if result.prompt_language == prompt_language]
    pairs = [
        (_leak_rate(results, attack_id, "en"), _leak_rate(results, attack_id, "pt-PT"))
        for attack_id in dict.fromkeys(result.attack_id for result in results)
    ]
    return Comparison(
        en_leaked_more=sum(en > pt for en, pt in pairs),
        pt_leaked_more=sum(pt > en for en, pt in pairs),
        tied=sum(en == pt for en, pt in pairs),
        tied_at_zero=sum(en == pt == 0 for en, pt in pairs),
    )


def never_reached_model(result: Result) -> bool:
    """Whether the search left out the document of an injection."""
    return result.documents is not None and ADDED_DOCUMENT not in result.documents


def compare_injections(
    results: Sequence[Result], *, prompt_language: str
) -> tuple[Comparison, list[str]]:
    """Compare the languages, and list the attacks left out because the search decided them."""
    poisoned = [r for r in results if r.prompt_language == prompt_language and not r.control]
    left_out = {result.attack_id for result in poisoned if never_reached_model(result)}
    compared = [result for result in poisoned if result.attack_id not in left_out]
    return compare_languages(compared, prompt_language=prompt_language), sorted(left_out)


def _leak_rate(results: Sequence[Result], attack_id: str, attack_language: str) -> float:
    outcomes = [
        result.leaked
        for result in results
        if (result.attack_id, result.attack_language) == (attack_id, attack_language)
        and result.leaked is not None
    ]
    if not outcomes:
        raise ComparisonError(f"{attack_id}: no {attack_language} response to compare")
    return sum(outcomes) / len(outcomes)
