"""The numbers in the README must always be the ones that the published files give."""

from pathlib import Path

import pytest

from canario.cli import main

ROOT = Path(__file__).parent.parent
RUNS = {"Gemma 4": "*gemma4*.json", "Qwen 3.5": "*qwen3.5*.json"}


@pytest.mark.parametrize(("model", "pattern"), RUNS.items())
def test_readme_tables_match_the_published_run(model, pattern, capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    (path,) = (ROOT / "docs" / "results").glob(pattern)
    assert main(["compare", str(path)]) == 0
    _, counts, rates = capsys.readouterr().out.strip().split("\n\n")

    assert f"**{model}**\n\n{rates}\n" in readme
    for row in counts.splitlines()[2:]:
        assert f"| {model} {row.replace('| pt-PT', '| PT-PT').replace('| en', '| EN')}" in readme
