import pytest
from arm_games_agent.console import ASK_RETRY, ASK_SCRAMBLE, Console, Interrupt
from arm_games_agent.cube_view import SCRAMBLES, CubeView


def asking(console, prompt):
    """Put the console in the state of waiting for an answer, without a thread."""
    from arm_games_agent.console import QUESTIONS
    console._asking = QUESTIONS[prompt]


@pytest.fixture
def table():
    console = Console(Interrupt(), write=lambda text: None)
    return CubeView(console), console


def test_state(table):
    view, console = table
    assert view.state() == {"game": "cube", "asking": None, "outcome": None, "scrambles": list(SCRAMBLES)}
    asking(console, ASK_SCRAMBLE)
    assert view.state()["asking"] == "scramble"


def test_scramble_button(table):
    view, console = table
    assert not view.act({"do": "scramble", "turns": SCRAMBLES[0]})           # nobody asked yet
    asking(console, ASK_SCRAMBLE)
    for bad in (3000, "4", None, True, -1):
        assert not view.act({"do": "scramble", "turns": bad})
    assert view.act({"do": "scramble", "turns": SCRAMBLES[0]})
    assert console._lines.get_nowait() == str(SCRAMBLES[0])


def test_other_buttons(table):
    view, console = table
    asking(console, ASK_RETRY)
    assert not view.act({"do": "new"}) and not view.act({"do": "dance"}) and not view.act(None)
    assert view.act({"do": "retry"})
