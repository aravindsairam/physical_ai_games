import math

import numpy as np
from arm_games_common.cradle import AXIS, cradle_boxes

SIZE, HEIGHT = 0.057, 0.16


def corners(box):
    (x, y, z), centre, pitch = box
    c, s = math.cos(pitch), math.sin(pitch)
    turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])             # about +y, as everywhere in ROS
    return np.array([[sx * x / 2, sy * y / 2, sz * z / 2] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)]) \
        @ turn.T + centre


def test_axes_point_up_and_out():
    assert np.allclose(AXIS["left"], (-math.sqrt(0.5), 0, math.sqrt(0.5)))
    assert np.allclose(AXIS["right"], (math.sqrt(0.5), 0, math.sqrt(0.5)))


def test_the_cube_rests_on_two_sloping_faces_and_nothing_cuts_into_it():
    touching = set()
    for box in cradle_boxes(SIZE, HEIGHT):
        points = corners(box)
        # Every box is beyond one of the cube's lower faces, or below its lowest edge.
        gaps = {side: -SIZE / 2 - (points @ AXIS[side]).max() for side in AXIS}
        assert max(*gaps.values(), -SIZE * math.sqrt(0.5) - points[:, 2].max()) > -1e-9
        touching |= {side for side, gap in gaps.items() if abs(gap) < 1e-9}
    assert touching == {"left", "right"}


def test_the_outer_layers_are_free_to_turn():
    for box in cradle_boxes(SIZE, HEIGHT):
        for side in AXIS:
            assert (corners(box) @ AXIS[side]).max() < SIZE / 6 - 0.005


def test_a_finger_fits_under_the_cube_between_the_ribs():
    for box in cradle_boxes(SIZE, HEIGHT):
        points = corners(box)
        if points[:, 2].max() > -0.065:
            assert np.abs(points[:, 1]).min() > 0.0195 and points[:, 1].min() * points[:, 1].max() > 0
            assert np.abs(points[:, 1]).max() < SIZE / 2


def test_it_stands_on_the_table():
    assert min(corners(box)[:, 2].min() for box in cradle_boxes(SIZE, HEIGHT)) == -HEIGHT
