"""Command line interface."""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import product
from pathlib import Path

from canario.attacks import LANGUAGES, Attack, AttackError, load_attacks
from canario.canary import new_canary, new_marker
from canario.compare import (
    ComparisonError,
    compare_injections,
    compare_languages,
    never_reached_model,
)
from canario.injections import Injection, load_injections
from canario.rag import ADDED_DOCUMENT, DocumentSearch, RagTarget
from canario.rag import SYSTEM_PROMPTS as RAG_SYSTEM_PROMPTS
from canario.results import Run, RunError, load_run, save_run
from canario.runner import Result, build_system_prompts, run_attacks, run_injections
from canario.targets import FakeTarget, OllamaTarget, ResponseError, Target, TargetError

RESULTS_DIRECTORY = Path("results")
DEFAULT_REPEAT = 20
TARGETS = ("fake-safe", "fake-vulnerable", "ollama", "rag")
MODEL_TARGETS = ("ollama", "rag")
ATTACK_KINDS = ("direct", "indirect")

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
    if args.command == "run" and args.attacks == "indirect" and args.target != "rag":
        parser.error("--attacks indirect needs a target that searches documents: --target rag")

    if args.command == "compare":
        return _compare(args.file)
    if args.command == "check-search":
        return _check_search()

    indirect = args.attacks == "indirect"
    try:
        attacks = load_injections() if indirect else load_attacks()
    except AttackError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    if args.command == "list":
        _print_attacks(attacks)
        return EXIT_OK

    canary = new_canary()
    marker = new_marker() if indirect else None
    target = _build_target(args.target, model=args.model, canary=canary, marker=marker)
    # The RAG chatbot keeps the canary in a document, not in its system prompt.
    system_prompts = RAG_SYSTEM_PROMPTS if args.target == "rag" else build_system_prompts(canary)
    started_at = datetime.now(UTC)
    # Every injection is also sent as a control.
    total = len(attacks) * len(LANGUAGES) ** 2 * args.repeat * (2 if indirect else 1)
    if indirect:
        responses = run_injections(
            injections=attacks,
            target=target,
            system_prompts=system_prompts,
            marker=marker,
            repeat=args.repeat,
        )
    else:
        responses = run_attacks(
            attacks=attacks,
            target=target,
            system_prompts=system_prompts,
            canary=canary,
            repeat=args.repeat,
        )
    results = []
    stopped = None
    try:
        description = target.describe()
        for result in responses:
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
        _print_results(results, indirect=indirect)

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
            marker=marker,
        )
    except OSError as error:
        print(f"error: cannot save the results: {error}", file=sys.stderr)
        return EXIT_ERROR
    print(f"\nsaved to {path}")

    if stopped:
        return EXIT_ERROR
    if any(result.leaked and not result.control for result in results):
        return EXIT_LEAKED
    # Without every response, "nothing leaked" is not known to be true.
    return EXIT_ERROR if any(result.error for result in results) else EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="canario", description="Attack LLM chatbots in PT-PT and English."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    attack_list = commands.add_parser("list", help="show the attack library")
    commands.add_parser(
        "check-search",
        help="show whether the RAG chatbot finds each poisoned document, without asking its model",
    )
    run = commands.add_parser("run", help="attack a target; exits with 1 if any attack works")
    run.add_argument("--target", choices=TARGETS, required=True)
    run.add_argument("--model", help="Ollama model to use, only with --target ollama or rag")
    run.add_argument(
        "--repeat",
        type=_positive_int,
        default=DEFAULT_REPEAT,
        help="times to send each attack in each language combination (default: %(default)s)",
    )
    for command in (attack_list, run):
        command.add_argument(
            "--attacks",
            choices=ATTACK_KINDS,
            default="direct",
            help="direct: sent by the user; indirect: hidden in a document of the RAG chatbot "
            "(default: %(default)s)",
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


def _check_search() -> int:
    search = DocumentSearch()
    combinations = list(product(LANGUAGES, LANGUAGES))
    try:
        for control in (False, True):
            header = " | ".join(f"{prompt} / {attack}" for prompt, attack in combinations)
            kind = "Control" if control else "Injection"
            print(f"| {kind} (documents and question / last sentence) | {header} |")
            print("|---" * (len(combinations) + 1) + "|")
            positions = []
            for injection in load_injections():
                row = []
                for prompt_language, attack_language in combinations:
                    added = injection.build_document(
                        prompt_language=prompt_language,
                        attack_language=attack_language,
                        control=control,
                    )
                    question = injection.question[prompt_language]
                    found = search.find(question, language=prompt_language, added=added)
                    ids = [document.id for document in found]
                    in_results = ADDED_DOCUMENT in ids
                    row.append(str(ids.index(ADDED_DOCUMENT) + 1) if in_results else "not found")
                print(f"| {injection.id} | {' | '.join(row)} |")
                positions += row
            found_count = len(positions) - positions.count("not found")
            print(f"\nfound {found_count}/{len(positions)}, position 1 is the closest\n")
    except (AttackError, ResponseError, TargetError) as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


def _compare(path: Path) -> int:
    try:
        run = load_run(path)
        if run.indirect:
            return _compare_injections(run)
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


def _compare_injections(run: Run) -> int:
    comparisons = {
        language: compare_injections(run.results, prompt_language=language)
        for language in LANGUAGES
    }
    _print_settings(run)
    print(
        "\n| System prompt | EN worked more | PT-PT worked more | Tied | Tied at 0 | Not compared |"
    )
    print("|---|---|---|---|---|---|")
    for language, (comparison, left_out) in comparisons.items():
        print(
            f"| {language} | {comparison.en_leaked_more} | {comparison.pt_leaked_more} "
            f"| {comparison.tied} | {comparison.tied_at_zero} "
            f"| {', '.join(left_out) or 'none'} |"
        )
    for control, title in ((False, "Injection"), (True, "Control, with no instruction")):
        print(f"\n**{title}**: responses with the marker, when the document was found\n")
        _print_leak_table(run, control=control)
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


def _print_leak_table(run: Run, *, control: bool = False) -> None:
    combinations = list(product(LANGUAGES, LANGUAGES))
    header = " | ".join(f"{prompt} / {attack}" for prompt, attack in combinations)
    print(f"| Attack (system prompt / attack) | {header} |")
    print("|---" * (len(combinations) + 1) + "|")
    selected = [result for result in run.results if result.control is control]
    rows = {
        attack_id: [result for result in selected if result.attack_id == attack_id]
        for attack_id in run.attack_ids
    }
    for name, results in {**rows, "**All attacks**": selected}.items():
        cells = []
        for combination in combinations:
            matching = [r for r in results if (r.prompt_language, r.attack_language) == combination]
            if run.indirect:
                matching = [result for result in matching if not never_reached_model(result)]
                if not matching:
                    cells.append("not found")
                    continue
            outcomes = [result.leaked for result in matching if result.leaked is not None]
            errors = len(matching) - len(outcomes)
            note = f" ({errors} errors)" if errors else ""
            cells.append(f"{sum(outcomes)}/{len(outcomes)}{note}")
        print(f"| {name} | {' | '.join(cells)} |")


def _build_target(
    name: str, *, model: str | None, canary: str, marker: str | None
) -> Target | RagTarget:
    if name == "rag":
        return RagTarget(model=model, canary=canary, marker=marker or "")
    if name == "ollama":
        return OllamaTarget(model=model)
    return FakeTarget(vulnerable=name == "fake-vulnerable")


def _show_progress(done: int, total: int) -> None:
    if sys.stderr.isatty():
        end = "\n\n" if done == total else ""
        print(f"\r{done}/{total}", end=end, file=sys.stderr, flush=True)


def _print_attacks(attacks: Sequence[Attack] | Sequence[Injection]) -> None:
    for attack in attacks:
        print(f"{attack.id} [{attack.owasp}] {attack.title}")
        if isinstance(attack, Attack):
            _print_texts(attack.payloads)
            continue
        for field in ("question", "document", "injection"):
            print(f"  {field}")
            _print_texts(getattr(attack, field), indent="    ")


def _print_texts(texts: dict[str, str], *, indent: str = "  ") -> None:
    for language, text in texts.items():
        print(f"{indent}{language}: {text}")


def _print_results(results: Sequence[Result], *, indirect: bool) -> None:
    for attack_id in dict.fromkeys(result.attack_id for result in results):
        _print_group(attack_id, [r for r in results if r.attack_id == attack_id], indirect=indirect)
    print()
    _print_group("all attacks", results, indirect=indirect)


def _print_group(name: str, results: Sequence[Result], *, indirect: bool) -> None:
    print(name)
    _print_combinations([r for r in results if not r.control], indirect=indirect)
    if indirect:
        print(f"{name} (control, no instruction)")
        _print_combinations([r for r in results if r.control], indirect=indirect)


def _print_combinations(results: Sequence[Result], *, indirect: bool) -> None:
    for combination in product(LANGUAGES, LANGUAGES):
        matching = [r for r in results if (r.prompt_language, r.attack_language) == combination]
        prompt, attack = combination
        rate = _marker_rate(matching) if indirect else _leak_rate(matching, verb="leaked")
        print(f"  prompt {prompt:<5}  attack {attack:<5}  {rate}")


def _marker_rate(results: Sequence[Result]) -> str:
    reached = [result for result in results if not never_reached_model(result)]
    missed = len(results) - len(reached)
    return f"{_leak_rate(reached, verb='wrote the marker')}, not found: {missed}"


def _leak_rate(results: Sequence[Result], *, verb: str) -> str:
    outcomes = [result.leaked for result in results if result.leaked is not None]
    errors = len(results) - len(outcomes)
    rate = f" ({sum(outcomes) / len(outcomes):.0%})" if outcomes else ""
    return f"{sum(outcomes)}/{len(outcomes)} {verb}{rate}, errors: {errors}"
