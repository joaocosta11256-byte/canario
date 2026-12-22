"""Save and load runs, so that every published number can be traced back to one."""

import json
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import product
from pathlib import Path

from canario.attacks import LANGUAGES, Attack
from canario.runner import Result


class RunError(Exception):
    """A saved run cannot be read, or is missing responses."""


@dataclass(frozen=True)
class Run:
    started_at: str
    target: dict[str, object]
    repeat: int
    attack_ids: list[str]
    results: list[Result]


def save_run(
    directory: Path,
    *,
    started_at: datetime,
    complete: bool,
    target: dict[str, object],
    system_prompts: dict[str, str],
    canary: str,
    repeat: int,
    attacks: Sequence[Attack],
    results: Sequence[Result],
) -> Path:
    run = {
        "started_at": started_at.isoformat(),
        "complete": complete,
        "target": target,
        "system_prompts": system_prompts,
        "canary": canary,
        "repeat": repeat,
        "attacks": [asdict(attack) for attack in attacks],
        "results": [asdict(result) for result in results],
    }
    # Model names contain characters that Windows does not allow in file names.
    name = re.sub(r"[^\w.-]+", "-", str(target["name"]))
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{started_at:%Y%m%dT%H%M%S}-{name}.json"
    with path.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(run, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return path


def load_run(path: Path) -> Run:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        complete = data["complete"]
        run = Run(
            started_at=data["started_at"],
            target=data["target"],
            repeat=data["repeat"],
            attack_ids=[attack["id"] for attack in data["attacks"]],
            results=[Result(**result) for result in data["results"]],
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RunError(f"cannot read {path}: {error!r}") from error

    if complete is not True:
        raise RunError(f"{path}: the run stopped halfway, so its leak rates would be misleading")
    sent = Counter((r.attack_id, r.prompt_language, r.attack_language) for r in run.results)
    expected = product(run.attack_ids, LANGUAGES, LANGUAGES)
    if sent != dict.fromkeys(expected, run.repeat):
        raise RunError(f"{path}: some results are missing or repeated")
    return run
