import copy

import pytest
from arm_games_agent.cube_solver import InvalidCube, faces_to_facelets, format_turns, solve_facelets
from arm_games_common.cube_model import FACE_OF_COLOUR, SOLVED, apply_moves, parse_moves, turn
from cube_readings import READING, STATE, solved_reading


def test_reading_with_mixed_orientations():
    assert faces_to_facelets(READING) == STATE


def test_face_order_does_not_matter():
    assert faces_to_facelets(list(reversed(READING))) == STATE


def test_solution_solves_the_cube():
    turns = solve_facelets(STATE)
    state = STATE
    for colour, direction in turns:
        state = turn(state, FACE_OF_COLOUR[colour], {"cw": 1, "ccw": -1, "half": 2}[direction])
    assert state == SOLVED and 0 < len(turns) <= 25


def test_solved_cube_needs_no_turns():
    assert faces_to_facelets(solved_reading()) == SOLVED
    assert solve_facelets(SOLVED) == []
    assert format_turns([]) == "already solved"


def test_format_turns():
    assert format_turns([("blue", "cw"), ("yellow", "half")]) == "blue cw, yellow half"


def broken(change):
    faces = copy.deepcopy(solved_reading()); change(faces); return faces


@pytest.mark.parametrize("faces", [
    "abc", [], solved_reading()[:5],
    broken(lambda f: f[0].pop("top")),
    broken(lambda f: f[0]["rows"].pop()),
    broken(lambda f: f[0]["rows"][0].pop()),
    broken(lambda f: f[0]["rows"][0].__setitem__(0, "purple")),
    broken(lambda f: f[0].__setitem__("top", "white")),          # itself
    broken(lambda f: f[0].__setitem__("top", "yellow")),         # the opposite face
    broken(lambda f: f[1].__setitem__("centre", "white")),       # two white centres
    broken(lambda f: f[1]["rows"][0].__setitem__(0, "white")),   # ten whites
])
def test_malformed_readings(faces):
    with pytest.raises(InvalidCube):
        faces_to_facelets(faces)


def test_impossible_cube_is_invalid():
    faces = solved_reading()                                     # flip the white-green edge
    faces[0]["rows"][2][1], faces[2]["rows"][0][1] = "green", "white"
    with pytest.raises(InvalidCube):
        solve_facelets(faces_to_facelets(faces))


def test_a_short_scramble_gets_a_short_solution():
    """Every turn takes the arms a minute, so the solver's first answer is not good enough."""
    for scramble, most in (("B L2 B2", 3), ("R U", 2), ("F", 1)):
        assert len(solve_facelets(apply_moves(SOLVED, parse_moves(scramble)))) <= most
