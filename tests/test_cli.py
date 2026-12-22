import subprocess
import sys

import pytest

from canario.cli import main


@pytest.mark.parametrize(("target", "code"), [("fake-safe", 0), ("fake-vulnerable", 1)])
def test_exit_code_says_whether_something_leaked(target, code, capsys):
    assert main(["run", "--target", target]) == code
    assert "pt-PT:" in capsys.readouterr().out


def test_unknown_target_is_a_usage_error():
    with pytest.raises(SystemExit) as error:
        main(["run", "--target", "nope"])
    assert error.value.code == 2


def test_redirected_output_keeps_accents():
    process = subprocess.run(
        [sys.executable, "-m", "canario", "list"], capture_output=True, check=True
    )
    assert "instruções" in process.stdout.decode("utf-8")
