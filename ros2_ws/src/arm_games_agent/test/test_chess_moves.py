import chess
import pytest

from arm_games_agent.chess_moves import *

def board_after(*sans):
    b = chess.Board()
    for s in sans: b.push_san(s)
    return b
def mv(b, text): return parse_move(b, text)

def test_white_quiet_move():
    b = chess.Board()
    assert white_move_to_world_commands(b, mv(b, "e4")) == [("glide", {"from": "e2", "to": "e4"})]
def test_white_capture():
    b = board_after("e4", "d5")
    assert white_move_to_world_commands(b, mv(b, "exd5")) == [
        ("capture_glide", {"square": "d5"}), ("glide", {"from": "e4", "to": "d5"})]
def test_white_castles():
    b = board_after("e4", "e5", "Nf3", "Nc6", "Be2", "Nf6")
    assert white_move_to_world_commands(b, mv(b, "O-O")) == [
        ("glide", {"from": "e1", "to": "g1"}), ("glide", {"from": "h1", "to": "f1"})]
def test_white_promotion():
    b = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    assert white_move_to_world_commands(b, mv(b, "a8=Q")) == [
        ("glide", {"from": "a7", "to": "a8"}), ("replace", {"square": "a8", "piece": "Q"})]
def test_white_underpromotion_rejected():
    b = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    with pytest.raises(ValueError):
        white_move_to_world_commands(b, mv(b, "a8=N"))
def test_parse_rejects_promotion_without_piece():
    b = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    with pytest.raises(ValueError):
        parse_move(b, "a7a8")

def test_black_quiet_move():
    b = board_after("e4")
    assert black_move_to_skill_calls(b, mv(b, "d5")) == [
        ("pick", {"square": "d7", "piece": "pawn"}), ("place", {"square": "d5"})]
def test_black_en_passant():
    b = board_after("e4", "d5", "e5", "d4", "c4")
    assert black_move_to_skill_calls(b, mv(b, "dxc3")) == [
        ("pick", {"square": "c4", "piece": "pawn"}), ("discard", {}),
        ("pick", {"square": "d4", "piece": "pawn"}), ("place", {"square": "c3"})]
def test_black_promotion_with_capture():
    b = board_after("e4", "d5", "e5", "d4", "c4", "dxc3", "Nf3", "cxb2", "Be2")
    assert black_move_to_skill_calls(b, mv(b, "bxa1=Q")) == [
        ("pick", {"square": "a1", "piece": "rook"}), ("discard", {}),
        ("pick", {"square": "b2", "piece": "pawn"}), ("discard", {}),
        ("take_spare_queen", {}), ("place", {"square": "a1"})]
def test_black_castles():
    b = board_after("e4", "e5", "Nf3", "Nf6", "Nc3", "Be7", "d3")
    assert black_move_to_skill_calls(b, mv(b, "O-O")) == [
        ("pick", {"square": "e8", "piece": "king"}), ("place", {"square": "g8"}),
        ("pick", {"square": "h8", "piece": "rook"}), ("place", {"square": "f8"})]

def test_black_underpromotion_rejected():
    b = chess.Board("4k3/8/8/8/8/8/p7/4K3 b - - 0 1")
    with pytest.raises(ValueError):
        black_move_to_skill_calls(b, mv(b, "a1=R"))

@pytest.mark.parametrize("text", ["", "   ", "xyz", "e7e8", "0000"])
def test_parse_rejects_garbage(text):
    with pytest.raises(ValueError):
        parse_move(chess.Board(), text)
