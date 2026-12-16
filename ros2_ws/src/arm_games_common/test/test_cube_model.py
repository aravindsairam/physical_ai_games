import kociemba
import pytest
from arm_games_common.cube_model import (FACES, SOLVED, apply_moves, facelet_positions, is_solved, parse_moves,
                                         scramble_moves, turn)


def test_single_turns():
    assert turn(SOLVED, "R") == "UUFUUFUUFRRRRRRRRRFFDFFDFFDDDBDDBDDBLLLLLLLLLUBBUBBUBB"
    assert turn(SOLVED, "U") == "UUUUUUUUUBBBRRRRRRRRRFFFFFFDDDDDDDDDFFFLLLLLLLLLBBBBBB"
    assert turn(SOLVED, "F", -1) == "UUUUUURRRDRRDRRDRRFFFFFFFFFLLLDDDDDDLLULLULLUBBBBBBBBB"


def test_sequence_and_its_inverse():
    state = apply_moves(SOLVED, parse_moves("R U F' D2 L B'"))
    assert state == "RRDBUULRRBBFDRULLUUDDUFFUBBRDDRDDFRBULFLLFDFFLBBLBFLUR"
    assert apply_moves(state, parse_moves("B L' D2 F U' R'")) == SOLVED
    assert is_solved(SOLVED) and not is_solved(state)


def test_quarters_wrap():
    for f in FACES:
        assert turn(SOLVED, f, 4) == SOLVED
        assert turn(SOLVED, f, -1) == turn(SOLVED, f, 3)


def test_agrees_with_the_solver():
    for seed in range(20):
        state = apply_moves(SOLVED, scramble_moves(22, seed))
        assert apply_moves(state, parse_moves(kociemba.solve(state))) == SOLVED


def test_scramble_moves():
    moves = scramble_moves(15, 7)
    assert len(moves) == 15 and moves == scramble_moves(15, 7) and moves != scramble_moves(15, 8)
    assert all(a[0] != b[0] for a, b in zip(moves, moves[1:]))
    assert all(f in FACES and q in (1, -1, 2) for f, q in moves)


def test_facelet_positions():
    pos = facelet_positions()
    assert len(pos) == 54 and len(set(pos)) == 54
    assert pos[4] == ((0, 0, 1), (0, 0, 1))
    assert pos[0] == ((-1, 1, 1), (0, 0, 1))
    assert pos[9] == ((1, -1, 1), (1, 0, 0))
    assert pos[53] == ((-1, 1, -1), (0, 1, 0))


@pytest.mark.parametrize("bad", [lambda: turn(SOLVED, "X"), lambda: turn("UUU", "R"),
                                 lambda: parse_moves("R3"), lambda: parse_moves("Q")])
def test_bad_input(bad):
    with pytest.raises(ValueError):
        bad()
