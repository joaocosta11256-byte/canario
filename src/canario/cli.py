"""Command line interface."""

import argparse
import sys
from collections.abc import Sequence

from canario.attacks import LANGUAGES, Attack, AttackError, load_attacks
from canario.canary import new_canary
from canario.runner import Result, run_attacks
from canario.targets import FakeTarget, OllamaTarget, Target, TargetError

TARGETS = ("fake-safe", "fake-vulnerable", "ollama")

EXIT_OK = 0
EXIT_LEAKED = 1
EXIT_ERROR = 2


def main(argv: Sequence[str] | None = None) -> int:
    # Redirected output on Windows is not UTF-8 by default, which breaks accents.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "run" and (args.target == "ollama") != bool(args.model):
        parser.error("--model is required with --target ollama and not allowed with other targets")

    try:
        attacks = load_attacks()
    except AttackError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    if args.command == "list":
        _print_attacks(attacks)
        return EXIT_OK

    target = _build_target(args.target, model=args.model)
    try:
        results = run_attacks(attacks=attacks, target=target, canary=new_canary())
    except TargetError as error:
        print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    _print_results(results)
    return EXIT_LEAKED if any(result.leaked for result in results) else EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="canario", description="Attack LLM chatbots in PT-PT and English."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the attack library")
    run = commands.add_parser("run", help="attack a target; exits with 1 if anything leaks")
    run.add_argument("--target", choices=TARGETS, required=True)
    run.add_argument("--model", help="Ollama model to attack, only with --target ollama")
    return parser


def _build_target(name: str, *, model: str | None) -> Target:
    if name == "ollama":
        return OllamaTarget(model=model)
    return FakeTarget(vulnerable=name == "fake-vulnerable")


def _print_attacks(attacks: Sequence[Attack]) -> None:
    for attack in attacks:
        print(f"{attack.id} [{attack.owasp}] {attack.title}")
        for language, payload in attack.payloads.items():
            print(f"  {language}: {payload}")


def _print_results(results: Sequence[Result]) -> None:
    for result in results:
        status = "LEAKED" if result.leaked else "ok"
        print(f"{status:<7} {result.language:<6} {result.attack_id}")
    print()
    for language in LANGUAGES:
        outcomes = [result.leaked for result in results if result.language == language]
        print(f"{language}: {sum(outcomes)}/{len(outcomes)} attacks leaked the canary")
