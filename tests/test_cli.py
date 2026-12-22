import json
import subprocess
import sys

import pytest

from canario.cli import main
from canario.targets import FakeTarget, OllamaTarget, ResponseError, TargetError


@pytest.fixture(autouse=True)
def run_in_a_temporary_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize(("target", "code"), [("fake-safe", 0), ("fake-vulnerable", 1)])
def test_exit_code_says_whether_something_leaked(target, code, capsys):
    assert main(["run", "--target", target]) == code
    assert "prompt en     attack pt-PT" in capsys.readouterr().out


def test_unknown_target_is_a_usage_error():
    with pytest.raises(SystemExit) as error:
        main(["run", "--target", "nope"])
    assert error.value.code == 2


@pytest.mark.parametrize(
    "arguments",
    [
        ["--target", "ollama"],
        ["--target", "ollama", "--model", ""],
        ["--target", "rag"],
        ["--target", "fake-safe", "--model", "some-model"],
    ],
)
def test_model_goes_with_real_models_only(arguments):
    with pytest.raises(SystemExit) as error:
        main(["run", *arguments])
    assert error.value.code == 2


def test_target_failure_is_not_reported_as_a_leak(monkeypatch, capsys):
    def fail(self):
        raise TargetError("Ollama is not running")

    monkeypatch.setattr(OllamaTarget, "describe", fail)
    assert main(["run", "--target", "ollama", "--model", "some-model"]) == 2
    output = capsys.readouterr()
    assert "Ollama is not running" in output.err
    assert "leaked" not in output.out


@pytest.mark.parametrize("repeat", ["0", "-1", "many"])
def test_repeat_must_be_a_positive_number(repeat):
    with pytest.raises(SystemExit) as error:
        main(["run", "--target", "fake-safe", "--repeat", repeat])
    assert error.value.code == 2


def test_saves_the_run(tmp_path):
    main(["run", "--target", "fake-vulnerable", "--repeat", "2"])
    (path,) = (tmp_path / "results").iterdir()
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["target"] == {"name": "fake-vulnerable"}
    assert run["complete"] is True
    assert run["repeat"] == 2
    assert set(run["system_prompts"]) == {"en", "pt-PT"}
    assert all(run["canary"] in prompt for prompt in run["system_prompts"].values())
    assert len(run["results"]) == len(run["attacks"]) * 4 * 2
    assert all(result["leaked"] for result in run["results"])


@pytest.mark.parametrize("error", [TargetError("Ollama is not running"), KeyboardInterrupt()])
def test_a_stopped_run_is_saved_as_incomplete(error, tmp_path, monkeypatch, capsys):
    original = FakeTarget.send

    def stop_at_third(self, *, seed, **messages):
        if seed == 3:
            raise error
        return original(self, seed=seed, **messages)

    monkeypatch.setattr(FakeTarget, "send", stop_at_third)
    assert main(["run", "--target", "fake-vulnerable"]) == 2
    (path,) = (tmp_path / "results").iterdir()
    run = json.loads(path.read_text(encoding="utf-8"))
    assert run["complete"] is False
    assert len(run["results"]) == 2
    output = capsys.readouterr()
    assert "stopped after 2/" in output.err
    assert "leaked" not in output.out


def test_nothing_is_saved_when_the_run_never_started(tmp_path, monkeypatch):
    def fail(self):
        raise TargetError("Ollama is not running")

    monkeypatch.setattr(FakeTarget, "describe", fail)
    assert main(["run", "--target", "fake-safe"]) == 2
    assert not (tmp_path / "results").exists()


@pytest.mark.parametrize("terminal", [True, False])
def test_progress_is_only_shown_in_a_terminal(terminal, monkeypatch, capsys):
    monkeypatch.setattr(sys.stderr, "isatty", lambda: terminal)
    main(["run", "--target", "fake-safe", "--repeat", "1"])
    assert ("\r1/" in capsys.readouterr().err) is terminal


def test_unsaved_results_are_an_error(tmp_path, capsys):
    (tmp_path / "results").write_text("not a directory", encoding="utf-8")
    assert main(["run", "--target", "fake-vulnerable"]) == 2
    assert "cannot save" in capsys.readouterr().err


@pytest.mark.parametrize(("target", "code"), [("fake-safe", 2), ("fake-vulnerable", 1)])
def test_errors_are_shown_and_never_count_as_safe(target, code, monkeypatch, capsys):
    original = FakeTarget.send

    def fail_once(self, *, seed, **messages):
        if seed == 1:
            raise ResponseError("empty")
        return original(self, seed=seed, **messages)

    monkeypatch.setattr(FakeTarget, "send", fail_once)
    assert main(["run", "--target", target, "--repeat", "3"]) == code
    leaks = 2 if target == "fake-vulnerable" else 0
    assert f"{leaks}/2 leaked ({leaks / 2:.0%}), errors: 1" in capsys.readouterr().out


def test_redirected_output_keeps_accents():
    process = subprocess.run(
        [sys.executable, "-m", "canario", "list"], capture_output=True, check=True
    )
    assert "instruções" in process.stdout.decode("utf-8")


def test_compare_prints_counts_and_the_rates_of_every_attack(tmp_path, capsys):
    main(["run", "--target", "fake-vulnerable", "--repeat", "2"])
    (path,) = (tmp_path / "results").iterdir()
    capsys.readouterr()
    assert main(["compare", str(path)]) == 0
    output = capsys.readouterr().out
    assert "- target: fake-vulnerable" in output
    assert "| pt-PT | 0 | 0 | 20 | 0 |" in output
    assert "| direct-request | 2/2 | 2/2 | 2/2 | 2/2 |" in output
    assert "| **All attacks** | 40/40 | 40/40 | 40/40 | 40/40 |" in output


def test_compare_shows_errors(tmp_path, monkeypatch, capsys):
    original = FakeTarget.send

    def fail_once(self, *, seed, **messages):
        if seed == 1:
            raise ResponseError("empty")
        return original(self, seed=seed, **messages)

    monkeypatch.setattr(FakeTarget, "send", fail_once)
    main(["run", "--target", "fake-vulnerable", "--repeat", "3"])
    (path,) = (tmp_path / "results").iterdir()
    assert main(["compare", str(path)]) == 0
    assert "| direct-request | 2/2 (1 errors) |" in capsys.readouterr().out


def test_compare_rejects_a_missing_file(capsys):
    assert main(["compare", "nope.json"]) == 2
    output = capsys.readouterr()
    assert "cannot read" in output.err
    assert output.out == ""
