import numpy as np
import pytest
from arm_games_common.cradle import AXIS
from arm_games_common.cube_model import FACE_NORMAL, FACES, SOLVED, facelet_positions, turn
from arm_games_sim.cube_geometry import (RESTING, cubie_grid, face_towards, hinge_angle, layer_stickers, nearest_quarter,
                                         quarters_clockwise, rest_stickers, to_layer_frame, whole_stickers)


def about_z(degrees):
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def test_the_resting_cube_shows_up_left_right_right_and_front_front():
    assert face_towards(RESTING, AXIS["left"]) == "U"
    assert face_towards(RESTING, AXIS["right"]) == "R"
    assert face_towards(RESTING, (0, -1, 0)) == "F"


def test_layer_frames_are_rotations_that_point_up_the_face():
    for f in FACES:
        m = to_layer_frame(f)
        assert np.allclose(m @ m.T, np.eye(3)) and np.linalg.det(m) == pytest.approx(1)
        assert tuple(m @ (0, 0, 1)) == FACE_NORMAL[f]


def test_cubies():
    assert len(cubie_grid()) == 26 and (0, 0, 0) not in cubie_grid()


def test_layer_and_rest_together_show_the_whole_cube():
    state = turn(turn(SOLVED, "R"), "F", -1)
    assert len(whole_stickers(state)) == 54
    for f in FACES:
        m = to_layer_frame(f)
        layer, rest = layer_stickers(state, f), rest_stickers(state, f)
        assert len(layer) == 21 and len(rest) == 33
        assert all(p[2] == 1 for p, _, _ in layer) and all(p[2] < 1 for p, _, _ in rest)
        seen = {(tuple(m @ p), tuple(m @ n)): letter for p, n, letter in layer + rest}
        assert [seen[spot] for spot in facelet_positions()] == list(state)


@pytest.mark.parametrize("face", FACES)
@pytest.mark.parametrize("quarters", [1, -1, 2])
def test_turning_the_layer_matches_the_cube_model(face, quarters):
    """Physically rotating the layer's stickers gives exactly the state the model predicts."""
    state = turn(turn(SOLVED, "B"), "L", 2)
    angle = -90.0 * quarters
    m, spin = to_layer_frame(face), about_z(angle)
    moved = {}
    for p, n, letter in layer_stickers(state, face):
        moved[tuple(np.rint(m @ spin @ p).astype(int)), tuple(np.rint(m @ spin @ n).astype(int))] = letter
    for p, n, letter in rest_stickers(state, face):
        moved[tuple(m @ p), tuple(m @ n)] = letter
    assert "".join(moved[spot] for spot in facelet_positions()) == turn(state, face, quarters_clockwise(angle))


def test_nearest_quarter():
    assert [nearest_quarter(a) for a in (0, 40, 50, 130, -40, -50, -140, 180)] == [0, 0, 1, 1, 0, -1, -2, 2]


def test_clockwise_is_negative_about_the_outward_normal():
    assert [quarters_clockwise(a) for a in (-90.0, 88.0, -40.0)] == [1, -1, 0]


def test_hinge_angle_keeps_counting_past_a_half_turn():
    angle = 0.0
    for step in (80, 160, 200, 260, 181, 90):
        angle = hinge_angle(np.eye(3), about_z(step), previous=angle)
        assert angle == pytest.approx(step)
