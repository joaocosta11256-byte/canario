import json

import pytest

from canario.cli import main
from canario.results import RunError, load_run


@pytest.fixture
def saved_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    main(["run", "--target", "fake-vulnerable", "--repeat", "2"])
    (path,) = (tmp_path / "results").iterdir()
    return path


def change(path, edit):
    data = json.loads(path.read_text(encoding="utf-8"))
    edit(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_loads_a_saved_run(saved_run):
    run = load_run(saved_run)
    assert run.target == {"name": "fake-vulnerable"}
    assert run.repeat == 2
    assert len(run.results) == len(run.attack_ids) * 4 * 2
    assert all(result.leaked for result in run.results)


def test_a_stopped_run_is_rejected(saved_run):
    change(saved_run, lambda data: data.update(complete=False))
    with pytest.raises(RunError, match="stopped halfway"):
        load_run(saved_run)


@pytest.mark.parametrize(
    "edit",
    [
        lambda data: data["results"].pop(),
        lambda data: data["results"].append(data["results"][0]),
        lambda data: data["results"].__setitem__(-1, data["results"][0]),
    ],
)
def test_missing_or_repeated_results_are_rejected(edit, saved_run):
    change(saved_run, edit)
    with pytest.raises(RunError, match="missing or repeated"):
        load_run(saved_run)


@pytest.mark.parametrize("content", ["not json", "[]", "{}"])
def test_an_invalid_file_is_rejected(content, tmp_path):
    path = tmp_path / "run.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(RunError, match="cannot read"):
        load_run(path)
