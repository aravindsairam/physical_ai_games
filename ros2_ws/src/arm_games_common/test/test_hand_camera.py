import math
import re
from pathlib import Path

import numpy as np
import pytest

from arm_games_common.geometry import BoardGeometry
from arm_games_common.hand_camera import (CAMERA_IN_HAND, TCP_IN_HAND, camera_from_tcp, close_views, lean, overview, project,
                                          spot_under,
                                          tcp_for_camera)

G = BoardGeometry(square=0.040, near_edge_x=0.14, board_z=-0.138, tray_origin=(0.06, -0.24, -0.138),
                  tray_pitch=0.04, tray_cols=4, spare_queen=(0.06, 0.24, -0.138))
SQUARES = [f + r for f in "abcdefgh" for r in "12345678"]


def pixel(camera, point):
    return project(camera, [point])[0]


def test_whole_board_with_its_labels_is_in_the_overview():
    x0, x1, y = 0.14 - 0.02, 0.46 + 0.02, 0.18
    corners = project(overview(G), [(x, s * y, G.board_z) for x in (x0, x1) for s in (-1, 1)])
    assert corners.min() > 15 and corners.max() < 1024 - 15


def test_overview_is_the_right_way_up():
    camera = overview(G)
    a1, h1, a8 = (pixel(camera, G.square_center(s)) for s in ("a1", "h1", "a8"))
    assert a1[1] < a8[1] and h1[0] < a1[0]          # rank 1 at the top, file a on the right


@pytest.mark.parametrize("square", SQUARES)
def test_close_view_centres_the_square_rank_1_side_up(square):
    x, y, z = G.square_center(square)
    for camera in close_views(G, square):
        assert pixel(camera, (x, y, z + 0.025)) == pytest.approx((512, 512), abs=1)
        assert pixel(camera, (x + 0.04, y, z))[1] < pixel(camera, (x - 0.04, y, z))[1]


def test_far_squares_are_seen_from_the_robots_side_first_and_near_ones_from_whites():
    for square, robots_side_first in (("e1", True), ("e8", False)):
        x = G.square_center(square)[0]
        first, second = (camera[0, 3] for camera in close_views(G, square))
        assert (first < x < second) == robots_side_first and (second < x < first) != robots_side_first


def test_close_view_rejects_a_bad_square():
    with pytest.raises(ValueError):
        close_views(G, "z9")


def test_points_behind_the_camera_have_no_pixel():
    assert np.isnan(pixel(overview(G), (0.3, 0.0, 2.0))).all()


def test_tool_pose_puts_the_camera_where_it_should_be():
    for camera in [overview(G), *close_views(G, "a1"), *close_views(G, "e8")]:
        (x, y, z), (qx, qy, qz, qw) = tcp_for_camera(camera)
        rotation = np.array([
            [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw)],
            [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw)],
            [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy)]])
        tool = np.eye(4)
        tool[:3, :3], tool[:3, 3] = rotation, (x, y, z)
        assert tool @ np.linalg.inv(TCP_IN_HAND) @ CAMERA_IN_HAND == pytest.approx(camera, abs=1e-6)


def test_tool_frame_matches_the_robot_description():
    xacro = (Path(__file__).parents[2] / "arm_games_description" / "urdf" / "rebot_rs.urdf.xacro").read_text()
    xyz = [float(v) for v in re.search(r'name="tcp_xyz" default="([^"]+)"', xacro)[1].split()]
    rpy = [float(v) for v in re.search(r'name="tcp_rpy" default="([^"]+)"', xacro)[1].split()]
    assert TCP_IN_HAND[:3, 3] == pytest.approx(xyz)
    r, _, yaw = rpy
    rz = np.array([[np.cos(yaw), -np.sin(yaw), 0], [np.sin(yaw), np.cos(yaw), 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, np.cos(r), -np.sin(r)], [0, np.sin(r), np.cos(r)]])
    assert rpy[1] == 0 and TCP_IN_HAND[:3, :3] == pytest.approx(rz @ rx, abs=1e-6)


def test_camera_from_tcp_undoes_tcp_for_camera():
    for camera in [overview(G), *close_views(G, "c6")]:
        assert camera_from_tcp(*tcp_for_camera(camera)) == pytest.approx(camera, abs=1e-9)


@pytest.mark.parametrize("square", ["a1", "e4", "h8", "d7"])
def test_a_pixel_leads_back_to_the_spot_it_shows(square):
    x, y, z = G.square_center(square)
    spot = (x + 0.006, y - 0.004)
    for camera in [overview(G), *close_views(G, square)]:
        column, row = pixel(camera, (*spot, z))
        assert spot_under(camera, column, row, z) == pytest.approx(spot, abs=1e-9)


def test_a_line_of_sight_that_misses_the_board_plane():
    level = overview(G).copy()
    level[:3, :3] = [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]         # looking straight along +x
    assert spot_under(level, 512, 100, G.board_z) is None


def test_which_way_the_heads_lean():
    far_from_whites_side, far_from_robots_side = close_views(G, "e8")[0], close_views(G, "e1")[0]
    assert lean(far_from_whites_side, G, "e8") == "bottom"       # the hand looks back towards the robot
    assert lean(far_from_robots_side, G, "e1") == "top"
    for square in SQUARES:
        assert {lean(view, G, square) for view in close_views(G, square)} == {"top", "bottom"}


def test_camera_body_sits_behind_the_lens():
    from arm_games_common.hand_camera import CAMERA_BODY, CAMERA_BODY_CENTRE, CAMERA_PITCH
    c, s = math.cos(CAMERA_PITCH), math.sin(CAMERA_PITCH)
    front = np.array([c, 0.0, -s])                          # the body's +x after pitching about +y
    assert np.allclose(front, -CAMERA_IN_HAND[:3, 2])
    lens = np.array(CAMERA_BODY_CENTRE) + front * CAMERA_BODY[0] / 2
    assert 0.0 < (CAMERA_IN_HAND[:3, 3] - lens) @ front < 0.004
