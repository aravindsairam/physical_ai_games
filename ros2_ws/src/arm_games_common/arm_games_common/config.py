"""Find the repository and read config/arm_games.yaml."""
import os
from pathlib import Path

import yaml

CONFIG_FILE = Path("config") / "arm_games.yaml"


def repo_root() -> Path:
    env = os.environ.get("ARM_GAMES_ROOT")
    if env:
        return Path(env)
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / CONFIG_FILE).is_file():
            return folder
    raise RuntimeError(f"not inside the arm_games repository (no {CONFIG_FILE}); set ARM_GAMES_ROOT")


def load_config(path: Path | None = None) -> dict:
    with open(path or repo_root() / CONFIG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)
