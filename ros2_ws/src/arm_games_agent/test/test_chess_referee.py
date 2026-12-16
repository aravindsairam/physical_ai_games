import chess
import pytest

from arm_games_agent.chess_referee import *

def test_report():
    r = ChessReferee(); r.push_white("e4")
    assert r.check_report("e2e4") == CORRECT
    assert r.check_report("e4") == CORRECT
    assert r.check_report("d4") == INCORRECT
    assert r.check_report("banana") == INCORRECT

def test_push_white_rejects_illegal():
    with pytest.raises(ValueError):
        ChessReferee().push_white("e5")

def test_announce_then_end_turn():
    r = ChessReferee(); r.push_white("e4")
    assert r.end_turn({}) == ANNOUNCE_FIRST
    assert r.announce("Ke7") == ILLEGAL
    assert r.announce("e5") == LEGAL
    expected = r.expected_after_pending()
    assert expected["e5"] == "p" and "e7" not in expected
    wrong = dict(expected); del wrong["e5"]; wrong["e6"] = "p"
    assert r.end_turn(wrong) == MISMATCH
    assert r.board.turn == chess.BLACK                  # nothing was played
    assert r.end_turn(expected) == ACCEPTED
    assert r.score_sheet() == "1. e4 e5"

def test_checkmate_result():
    r = ChessReferee()
    for white, black in (("f3", "e5"), ("g4", "Qh4#")):
        r.push_white(white); r.announce(black); r.end_turn(r.expected_after_pending())
    assert r.result() == "0-1"

def test_announcing_again_replaces_the_move():
    r = ChessReferee(); r.push_white("e4"); r.announce("e5"); r.announce("c5")
    assert r.end_turn(r.expected_after_pending()) == ACCEPTED
    assert r.score_sheet() == "1. e4 c5"

def test_score_sheet_mid_move_and_empty():
    r = ChessReferee()
    assert r.score_sheet() == "" and r.result() is None
    r.push_white("e4")
    assert r.score_sheet() == "1. e4" and r.last_white_san() == "e4"

def test_underpromotion_by_black_is_not_announced():
    r = ChessReferee("4k3/8/8/8/8/8/p7/4K3 b - - 0 1")
    assert r.announce("a1=N") == ILLEGAL
    assert r.announce("a1=Q") == LEGAL

TWO_KNIGHTS = "4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1"          # both can go to d2

def test_ambiguous_report_is_not_called_a_misread():
    r = ChessReferee(TWO_KNIGHTS); r.push_white("Nbd2")
    assert r.check_report("Nd2") == AMBIGUOUS
    assert r.check_report("Nbd2") == CORRECT and r.check_report("Nfd2") == INCORRECT

def test_ambiguous_wording_does_not_hint_whether_the_square_is_right():
    r = ChessReferee(TWO_KNIGHTS); r.push_white("Ke2")
    assert r.check_report("Nd2") == AMBIGUOUS       # white did something else entirely

def test_ambiguous_announcement():
    r = ChessReferee("1n2k3/8/5n2/8/8/8/8/4K3 b - - 0 1")
    assert r.announce("Nd7") == AMBIGUOUS
    assert r.end_turn({}) == ANNOUNCE_FIRST
