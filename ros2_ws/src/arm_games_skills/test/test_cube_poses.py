import math

import numpy as np
import pytest
from arm_games_common.cradle import AXIS
from arm_games_skills.cube_poses import OTHER, choose_preroll, grip_pose, rolled
from arm_games_skills.poses import rotate_vector

H = math.pi / 2


def axes(quat):
    return [np.array(rotate_vector(quat, v)) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_grip_points_at_the_face_and_closes_front_to_back(side):
    xyz, quat = grip_pose(side, n=0.02, m=-0.011)
    closing, camera, approach = axes(quat)
    assert np.allclose(approach, -AXIS[side])
    assert abs(closing[1]) == pytest.approx(1.0)
    assert np.allclose(camera, AXIS[OTHER[side]])               # the hand camera is on the upper side
    assert np.allclose(xyz, 0.02 * AXIS[side] - 0.011 * AXIS[OTHER[side]])


def test_lift_is_straight_up():
    low, high = (np.array(grip_pose("left", n=0.0, lift=z)[0]) for z in (0.0, 0.07))
    assert np.allclose(high - low, (0, 0, 0.07))


def test_a_positive_roll_is_clockwise_looking_at_the_face():
    _, quat = grip_pose("left", n=0.0)
    before, _, look = axes(quat)
    after, _, still = axes(rolled(quat, H))
    assert np.allclose(look, still)
    # Looking along the tool, clockwise takes up to the right: right = look x up.
    assert np.allclose(after, np.cross(look, before))


def test_choose_preroll():
    assert choose_preroll(3.0, 3.0, H) == 0.0
    assert choose_preroll(3.0, 0.5, H) == pytest.approx(-H)
    assert choose_preroll(0.5, 3.0, -H) == pytest.approx(H)
    assert choose_preroll(3.0, 3.0, math.pi) == pytest.approx(-H)
    assert choose_preroll(3.0, 3.0, -math.pi) == pytest.approx(H)
    assert choose_preroll(0.2, 0.2, H) is None
