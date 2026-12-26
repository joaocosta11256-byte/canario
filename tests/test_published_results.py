"""The numbers in the README must always be the ones that the published files give."""

from pathlib import Path

import pytest

from canario.cli import main

ROOT = Path(__file__).parent.parent
RUNS = {"Gemma 4": "*-ollama-gemma4*.json", "Qwen 3.5": "*-ollama-qwen3.5*.json"}
INDIRECT_RUNS = {"Gemma 4": "*-rag-gemma4*.json", "Qwen 3.5": "*-rag-qwen3.5*.json"}


def compare_published_run(pattern, capsys):
    (path,) = (ROOT / "docs" / "results").glob(pattern)
    assert main(["compare", str(path)]) == 0
    return capsys.readouterr().out.strip().split("\n\n")


def assert_counts_in_readme(model, counts, readme):
    for row in counts.splitlines()[2:]:
        assert f"| {model} {row.replace('| pt-PT', '| PT-PT').replace('| en', '| EN')}\n" in readme


@pytest.mark.parametrize(("model", "pattern"), RUNS.items())
def test_readme_tables_match_the_published_run(model, pattern, capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    _, counts, rates = compare_published_run(pattern, capsys)

    assert f"**{model}**\n\n{rates}\n" in readme
    assert_counts_in_readme(model, counts, readme)


@pytest.mark.parametrize(("model", "pattern"), INDIRECT_RUNS.items())
def test_readme_tables_match_the_published_indirect_run(model, pattern, capsys):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    _, counts, _, injection, _, control = compare_published_run(pattern, capsys)

    assert f"**{model}, injection**\n\n{injection}\n" in readme
    assert f"**{model}, control**\n\n{control}\n" in readme
    assert_counts_in_readme(model, counts, readme)
