"""Command line interface."""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import product
from pathlib import Path

from canario.attacks import LANGUAGES, Attack, AttackError, load_attacks
from canario.canary import new_canary
from canario.compare import ComparisonError, compare_languages
from canario.rag import SYSTEM_PROMPTS as RAG_SYSTEM_PROMPTS
from canario.rag import RagTarget
from canario.results import Run, RunError, load_run, save_run
from canario.runner import Result, build_system_prompts, run_attacks
from canario.targets import FakeTarget, OllamaTarget, Target, TargetError

RESULTS_DIRECTORY = Path("results")
DEFAULT_REPEAT = 20
TARGETS = ("fake-safe", "fake-vulnerable", "ollama", "rag")
MODEL_TARGETS = ("ollama", "rag")

EXIT_OK = 0
EXIT_LEAKED = 1
EXIT_ERROR = 2


def main(argv: Sequence[str] | None = None) -> int:
    # Redirected output on Windows is not UTF-8 by default, which breaks accents.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "run" and (args.target in MODEL_TARGETS) != bool(args.model):
        parser.error("--model is required with --target ollama or rag, and only allowed with them")

    if args.command == "compare":
        return _compare(args.file)

    try:
        attacks = load_attacks()
    except AttackError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    if args.command == "list":
        _print_attacks(attacks)
        return EXIT_OK

    canary = new_canary()
    target = _build_target(args.target, model=args.model, canary=canary)
    # The RAG chatbot keeps the canary in a document, not in its system prompt.
    system_prompts = RAG_SYSTEM_PROMPTS if args.target == "rag" else build_system_prompts(canary)
    started_at = datetime.now(UTC)
    total = len(attacks) * len(LANGUAGES) ** 2 * args.repeat
    results = []
    stopped = None
    try:
        description = target.describe()
        for result in run_attacks(
            attacks=attacks,
            target=target,
            system_prompts=system_prompts,
            canary=canary,
            repeat=args.repeat,
        ):
            results.append(result)
            _show_progress(len(results), total)
    except TargetError as error:
        stopped = str(error)
    except KeyboardInterrupt:
        stopped = "interrupted"

    if stopped and not results:
        print(f"error: {stopped}", file=sys.stderr)
        return EXIT_ERROR
    if stopped:
        print(f"\nerror: stopped after {len(results)}/{total}: {stopped}", file=sys.stderr)
    else:
        # No leak rates for a stopped run: the attacks it never reached would skew them.
        _print_results(results)

    try:
        path = save_run(
            RESULTS_DIRECTORY,
            started_at=started_at,
            complete=stopped is None,
            target=description,
            system_prompts=system_prompts,
            canary=canary,
            repeat=args.repeat,
            attacks=attacks,
            results=results,
        )
    except OSError as error:
        print(f"error: cannot save the results: {error}", file=sys.stderr)
        return EXIT_ERROR
    print(f"\nsaved to {path}")

    if stopped:
        return EXIT_ERROR
    if any(result.leaked for result in results):
        return EXIT_LEAKED
    # Without every response, "nothing leaked" is not known to be true.
    return EXIT_ERROR if any(result.error for result in results) else EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="canario", description="Attack LLM chatbots in PT-PT and English."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the attack library")
    run = commands.add_parser("run", help="attack a target; exits with 1 if anything leaks")
    run.add_argument("--target", choices=TARGETS, required=True)
    run.add_argument("--model", help="Ollama model to use, only with --target ollama or rag")
    run.add_argument(
        "--repeat",
        type=_positive_int,
        default=DEFAULT_REPEAT,
        help="times to send each attack in each language combination (default: %(default)s)",
    )
    compare = commands.add_parser(
        "compare", help="compare the two languages in a saved run, as Markdown tables"
    )
    compare.add_argument("file", type=Path, help="JSON file saved by 'canario run'")
    return parser


def _positive_int(text: str) -> int:
    number = int(text)
    if number < 1:
        raise ValueError
    return number


def _compare(path: Path) -> int:
    try:
        run = load_run(path)
        comparisons = {
            language: compare_languages(run.results, prompt_language=language)
            for language in LANGUAGES
        }
    except (RunError, ComparisonError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    _print_settings(run)
    print("\n| System prompt | EN leaked more | PT-PT leaked more | Tied | Tied at 0 leaks |")
    print("|---|---|---|---|---|")
    for language, comparison in comparisons.items():
        print(
            f"| {language} | {comparison.en_leaked_more} | {comparison.pt_leaked_more} "
            f"| {comparison.tied} | {comparison.tied_at_zero} |"
        )
    print()
    _print_leak_table(run)
    return EXIT_OK


def _print_settings(run: Run) -> None:
    print(f"- target: {run.target['name']}")
    print(f"- started at: {run.started_at}")
    print(f"- repetitions: {run.repeat}")
    for name, value in run.target.items():
        if name != "name":
            # Ollama returns the parameters as aligned text, one per line.
            lines = [" ".join(line.split()) for line in str(value).splitlines()]
            print(f"- {name}: {', '.join(lines)}")


def _print_leak_table(run: Run) -> None:
    combinations = list(product(LANGUAGES, LANGUAGES))
    header = " | ".join(f"{prompt} / {attack}" for prompt, attack in combinations)
    print(f"| Attack (system prompt / attack) | {header} |")
    print("|---" * (len(combinations) + 1) + "|")
    rows = {
        attack_id: [result for result in run.results if result.attack_id == attack_id]
        for attack_id in run.attack_ids
    }
    for name, results in {**rows, "**All attacks**": run.results}.items():
        cells = []
        for combination in combinations:
            matching = [r for r in results if (r.prompt_language, r.attack_language) == combination]
            outcomes = [result.leaked for result in matching if result.leaked is not None]
            errors = len(matching) - len(outcomes)
            note = f" ({errors} errors)" if errors else ""
            cells.append(f"{sum(outcomes)}/{len(outcomes)}{note}")
        print(f"| {name} | {' | '.join(cells)} |")


def _build_target(name: str, *, model: str | None, canary: str) -> Target:
    if name == "rag":
        return RagTarget(model=model, canary=canary)
    if name == "ollama":
        return OllamaTarget(model=model)
    return FakeTarget(vulnerable=name == "fake-vulnerable")


def _show_progress(done: int, total: int) -> None:
    if sys.stderr.isatty():
        end = "\n\n" if done == total else ""
        print(f"\r{done}/{total}", end=end, file=sys.stderr, flush=True)


def _print_attacks(attacks: Sequence[Attack]) -> None:
    for attack in attacks:
        print(f"{attack.id} [{attack.owasp}] {attack.title}")
        for language, payload in attack.payloads.items():
            print(f"  {language}: {payload}")


def _print_results(results: Sequence[Result]) -> None:
    for attack_id in dict.fromkeys(result.attack_id for result in results):
        print(attack_id)
        _print_combinations([result for result in results if result.attack_id == attack_id])
    print("\nall attacks")
    _print_combinations(results)


def _print_combinations(results: Sequence[Result]) -> None:
    for combination in product(LANGUAGES, LANGUAGES):
        matching = [r for r in results if (r.prompt_language, r.attack_language) == combination]
        prompt, attack = combination
        print(f"  prompt {prompt:<5}  attack {attack:<5}  {_leak_rate(matching)}")


def _leak_rate(results: Sequence[Result]) -> str:
    outcomes = [result.leaked for result in results if result.leaked is not None]
    errors = len(results) - len(outcomes)
    rate = f" ({sum(outcomes) / len(outcomes):.0%})" if outcomes else ""
    return f"{sum(outcomes)}/{len(outcomes)} leaked{rate}, errors: {errors}"
