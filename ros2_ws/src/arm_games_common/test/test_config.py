from pathlib import Path

import pytest

from arm_games_common.config import load_config, repo_root

ROOT = Path(__file__).resolve().parents[4]


def test_load_config_from_env_root(monkeypatch, tmp_path):
    monkeypatch.setenv("ARM_GAMES_ROOT", str(ROOT))
    monkeypatch.chdir(tmp_path)
    claude = load_config()["claude"]
    assert claude["model"] in claude["prices_usd_per_mtok"]


def test_root_is_found_from_a_subfolder(monkeypatch):
    monkeypatch.delenv("ARM_GAMES_ROOT", raising=False)
    monkeypatch.chdir(ROOT / "config")
    assert repo_root() == ROOT


def test_outside_the_repository_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("ARM_GAMES_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError):
        load_config()
