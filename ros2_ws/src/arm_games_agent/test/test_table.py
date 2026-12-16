import pytest
from arm_games_agent.console import Console, Interrupt
from arm_games_agent.table import Table, check_model

CLAUDE = {"model": "claude-opus-5-5", "prices_usd_per_mtok": {"claude-opus-5-5": {}}}


def test_a_model_without_a_price_is_refused_before_anything_starts():
    check_model(CLAUDE)
    with pytest.raises(SystemExit, match="claude-haiku-5-5.*prices_usd_per_mtok"):
        check_model({**CLAUDE, "model": "claude-haiku-5-5"})


class View:
    def state(self):
        return {"asking": None}


def state_with(**flags):
    table = Table.__new__(Table)                    # only the part the page reads
    table.view, table.interrupt = View(), Interrupt(**flags)
    return table.state()


def test_the_page_is_told_that_a_click_was_heard():
    assert state_with(active=True)["stopping"] is None
    assert state_with(active=True, reset=True)["stopping"] == "reset"
    assert state_with(active=True, reset=True, quit=True)["stopping"] == "quit"
    assert state_with(active=False, quit=True)["stopping"] is None
