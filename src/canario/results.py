"""Save a run, so that every published number can be traced back to it."""

import json
import re
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from canario.attacks import Attack
from canario.runner import Result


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
