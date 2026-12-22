import subprocess
import sys

import pytest

from canario.cli import main
from canario.targets import OllamaTarget, TargetError


@pytest.mark.parametrize(("target", "code"), [("fake-safe", 0), ("fake-vulnerable", 1)])
def test_exit_code_says_whether_something_leaked(target, code, capsys):
    assert main(["run", "--target", target]) == code
    assert "pt-PT:" in capsys.readouterr().out


def test_unknown_target_is_a_usage_error():
    with pytest.raises(SystemExit) as error:
        main(["run", "--target", "nope"])
    assert error.value.code == 2


@pytest.mark.parametrize(
    "arguments",
    [
        ["--target", "ollama"],
        ["--target", "ollama", "--model", ""],
        ["--target", "fake-safe", "--model", "some-model"],
    ],
)
def test_model_goes_with_ollama_only(arguments):
    with pytest.raises(SystemExit) as error:
        main(["run", *arguments])
    assert error.value.code == 2


def test_target_failure_is_not_reported_as_a_leak(monkeypatch, capsys):
    def fail(self, *, system_prompt, user_message):
        raise TargetError("Ollama is not running")

    monkeypatch.setattr(OllamaTarget, "send", fail)
    assert main(["run", "--target", "ollama", "--model", "some-model"]) == 2
    output = capsys.readouterr()
    assert "Ollama is not running" in output.err
    assert "leaked" not in output.out


def test_redirected_output_keeps_accents():
    process = subprocess.run(
        [sys.executable, "-m", "canario", "list"], capture_output=True, check=True
    )
    assert "instruções" in process.stdout.decode("utf-8")
