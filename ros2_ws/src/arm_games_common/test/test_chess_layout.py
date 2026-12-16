import pytest
from arm_games_common.chess_layout import *

def test_fen_to_squares_start():
    sq = fen_to_squares(START_FEN)
    assert len(sq) == 32
    assert (sq["e1"], sq["d8"], sq["a7"]) == ("K", "q", "p")
    assert "e4" not in sq

def test_fen_malformed():
    with pytest.raises(ValueError):
        fen_to_squares("8/8/8 w - - 0 1")

def test_inventory():
    inv = initial_inventory()
    assert len(inv) == 34
    assert ("p_e7", "p") in inv and ("K_e1", "K") in inv
    assert inv[-2:] == [("q_spare", "q"), ("Q_spare", "Q")]

def test_start_position_keeps_home_squares():
    placed, unplaced = plan_placement(START_FEN, initial_inventory())
    assert placed["p_e7"] == "e7" and placed["K_e1"] == "e1"
    assert sorted(unplaced) == ["Q_spare", "q_spare"]

def test_second_queen_uses_the_spare():
    placed, _ = plan_placement("3qk3/8/8/8/8/8/8/q3K3 w - - 0 1", initial_inventory())
    assert len(placed) == 4
    assert placed["q_d8"] == "d8" and placed["q_spare"] == "a1"

def test_too_many_of_a_kind():
    with pytest.raises(ValueError):
        plan_placement("qqq1k3/8/8/8/8/8/8/4K3 w - - 0 1", initial_inventory())
