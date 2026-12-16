import chess
import pytest

from arm_games_agent.chess_referee import ChessReferee
from arm_games_agent.game_view import GameView


class FakeConsole:
    def __init__(self, asking="move"):
        self.asking, self.offers = asking, []

    def offer(self, word, to=None):
        self.offers.append((word, to))
        return to is None or to == self.asking


def make(fen=chess.STARTING_FEN, asking="move"):
    referee, console = ChessReferee(fen), FakeConsole(asking)
    return GameView(referee, console), referee, console


def test_state_at_the_start():
    view, _, _ = make()
    s = view.state()
    assert s["fen"] == chess.STARTING_FEN and s["asking"] == "move" and s["last_move"] is None
    assert s["legal"]["e2"] == ["e3", "e4"] and s["legal"]["g1"] == ["f3", "h3"] and "e7" not in s["legal"]


def test_state_only_changes_at_a_refresh():
    """The web page reads from another thread, so it must never see a half-made move."""
    view, referee, _ = make()
    referee.push_white("e4")
    assert view.state()["fen"] == chess.STARTING_FEN
    view.refresh()
    s = view.state()
    assert s["last_move"] == ["e2", "e4"] and s["legal"] == {}      # black to move: nothing for the owner


def test_check_and_result():
    view, _, _ = make("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert view.state()["check"] == "e1" and view.state()["result"] == "0-1"


def test_a_legal_move_is_offered_to_the_game():
    view, _, console = make()
    assert view.act({"do": "move", "from": "e2", "to": "e4"}) is True
    assert console.offers == [("e2e4", "move")]


def test_promotion_is_always_to_a_queen():
    view, _, console = make("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    assert view.state()["legal"]["a7"] == ["a8"]
    view.act({"do": "move", "from": "a7", "to": "a8"})
    assert console.offers == [("a7a8q", "move")]


@pytest.mark.parametrize("request_", [
    {"do": "move", "from": "e2", "to": "e5"}, {"do": "move", "from": "e7", "to": "e5"}, {"do": "move"},
    {"do": "move", "from": ["e2"], "to": {"a": 1}}, {"do": "fly"}, {}, [], "reset", None])
def test_bad_requests_are_refused(request_):
    view, _, console = make()
    assert view.act(request_) is False and console.offers == []


def test_buttons():
    view, _, console = make(asking="retry")
    for do in ("reset", "quit", "retry", "new"):
        view.act({"do": do})
    assert console.offers == [("reset", None), ("quit", None), ("retry", "retry"), ("new", "new")]


def test_the_outcome_is_shown_once_the_game_is_over():
    view, _, _ = make(asking="new")
    assert view.state()["outcome"] is None
    view.outcome = "black resigned"
    assert view.state()["outcome"] == "black resigned"


def test_a_promotion_without_a_queen_left_is_not_offered():
    view, _, _ = make("4k3/P7/8/8/8/8/8/Q2QK3 w - - 0 1")
    assert "a7" not in view.state()["legal"]
    view, _, _ = make("4k3/P7/8/8/8/8/8/3QK3 w - - 0 1")
    assert view.state()["legal"]["a7"] == ["a8"]
