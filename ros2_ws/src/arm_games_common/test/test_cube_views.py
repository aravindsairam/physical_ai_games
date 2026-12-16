import numpy as np
import pytest
from arm_games_common.cradle import AXIS
from arm_games_common.cube_views import CROP, VIEWS, upright
from arm_games_common.hand_camera import RESOLUTION, project

HALF = 0.057 / 2
FRONT, BACK = np.array([0.0, -1.0, 0.0]), np.array([0.0, 1.0, 0.0])
NORMAL = {"left": AXIS["left"], "right": AXIS["right"], "front": FRONT, "back": BACK}
# The neighbour that must be above each face in its picture.
ABOVE = {"left": "right", "right": "left", "front": "left", "back": "right"}


def in_picture(where, point):
    """Column and row in the picture Claude gets, after turning it upright and cropping."""
    view = VIEWS[where]
    column, row = project(view.camera, [point])[0]
    centre = (RESOLUTION - 1) / 2
    column, row = column - centre, row - centre
    if view.half_turn:
        column, row = -column, -row
    return np.array([column, row]) * RESOLUTION / CROP + centre


@pytest.mark.parametrize("where", VIEWS)
def test_the_face_is_seen_from_outside_and_upright(where):
    n, above = NORMAL[where], NORMAL[ABOVE[where]]
    middle = in_picture(where, n * HALF)
    top, bottom = in_picture(where, n * HALF + above * HALF), in_picture(where, n * HALF - above * HALF)
    assert abs(top[0] - bottom[0]) < 0.2 * abs(top[1] - bottom[1])      # its sides run up the picture
    assert top[1] < middle[1] < bottom[1]                               # rows count down
    right = np.cross(-n, above)                                         # right-hand side for someone facing it
    assert in_picture(where, n * HALF + right * HALF)[0] > middle[0] + 60
    towards_camera = VIEWS[where].camera[:3, 3] @ n
    assert towards_camera / np.linalg.norm(VIEWS[where].camera[:3, 3]) > np.cos(np.radians(40))


@pytest.mark.parametrize("where", VIEWS)
def test_the_whole_cube_is_in_the_picture_and_large(where):
    corners = [AXIS["left"] * a + AXIS["right"] * b + FRONT * c
               for a in (-HALF, HALF) for b in (-HALF, HALF) for c in (-HALF, HALF)]
    seen = np.array([in_picture(where, p) for p in corners])
    assert seen.min() > 40 and seen.max() < RESOLUTION - 40
    assert (seen.max(axis=0) - seen.min(axis=0)).min() > 350


def test_each_arm_looks_from_its_own_side():
    assert {w: v.arm for w, v in VIEWS.items()} == {"left": "left", "right": "right", "front": "left", "back": "right"}


def test_upright_crops_the_middle_and_turns_it():
    picture = np.zeros((RESOLUTION, RESOLUTION, 3), np.uint8)
    edge = (RESOLUTION - CROP) // 2
    picture[edge + 5:edge + 40, edge + 5:edge + 40] = 255               # top left of the middle part
    for where, corner in (("left", (20, 20)), ("front", (-20, -20))):
        out = upright(where, picture)
        assert out.shape == picture.shape and out[corner].min() > 200 and out[-corner[0], 20].max() < 50
