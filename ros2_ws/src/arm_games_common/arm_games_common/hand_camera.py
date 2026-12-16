"""The camera on the robot's hand: where it sits, where to hold it, and what it then sees.

Poses are 4x4 matrices. A camera looks along its -z axis with +y up, as in USD.
World is the arm's base frame. "Hand" is the gripper_end link: its origin is at the
fingertips and its +x axis points out of the gripper.
"""
import math

import numpy as np

from .geometry import BoardGeometry

RESOLUTION = 1024               # square pictures
FIELD_OF_VIEW_DEG = 62.0
OVERVIEW_HEIGHT, OVERVIEW_BACK = 0.38, 0.10
CLOSE_DISTANCE = 0.20
PIECE_MIDDLE = 0.025            # close views aim at the middle of a piece, not at the board
# Far squares are seen from the robot's side. Near ones are too close for that, so the hand
# reaches over them and looks back towards the robot.
FAR_FROM_BASE = 0.29
FAR_TILT_DEG, NEAR_TILT_DEG = 20.0, -25.0


def look_from(eye, target, up) -> np.ndarray:
    eye, forward = np.asarray(eye, float), np.asarray(target, float) - np.asarray(eye, float)
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, np.asarray(up, float))
    right /= np.linalg.norm(right)
    pose = np.eye(4)
    pose[:3, :3] = np.column_stack([right, np.cross(right, forward), -forward])
    pose[:3, 3] = eye
    return pose


# Above the gripper housing, aimed past the fingertips so they only show at the bottom edge.
CAMERA_EYE, CAMERA_TARGET, CAMERA_UP = (-0.09, 0.0, 0.075), (0.25, 0.0, 0.0), (0.0, 0.0, 1.0)
CAMERA_IN_HAND = look_from(CAMERA_EYE, CAMERA_TARGET, CAMERA_UP)
# Its body, in the hand's axes: size, centre, and how far it is pitched about +y to face along the lens.
CAMERA_BODY = (0.024, 0.034, 0.026)
CAMERA_BODY_CENTRE = tuple(float(v) for v in CAMERA_IN_HAND[:3, 3] + CAMERA_IN_HAND[:3, 2] * 0.014)
CAMERA_PITCH = math.atan2(CAMERA_EYE[2] - CAMERA_TARGET[2], CAMERA_TARGET[0] - CAMERA_EYE[0])
# The tool frame of the robot description: 10 mm behind the fingertips, +z out, +x closing.
TCP_IN_HAND = np.array([[0.0, 0.0, 1.0, -0.010], [1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]])


def overview(geom: BoardGeometry) -> np.ndarray:
    """Above the middle of the board, all of it in view, rank 1 at the top."""
    centre = np.array([geom.near_edge_x + 4 * geom.square, 0.0, geom.board_z])
    return look_from(centre + [-OVERVIEW_BACK, 0.0, OVERVIEW_HEIGHT], centre, (1, 0, 0))


def close_views(geom: BoardGeometry, square: str) -> list[np.ndarray]:
    """Two ways to lean in on one square, the better one first. The square is in the middle of the
    picture and further from the robot is up. One of the two is always within the arm's reach."""
    x, y, z = geom.square_center(square)
    target = np.array([x, y, z + PIECE_MIDDLE])
    away = np.array([x, y, 0.0]) / math.hypot(x, y)
    tilts = [FAR_TILT_DEG, NEAR_TILT_DEG] if math.hypot(x, y) > FAR_FROM_BASE else [NEAR_TILT_DEG, FAR_TILT_DEG]
    views = []
    for tilt in map(math.radians, tilts):
        eye = target + CLOSE_DISTANCE * (np.array([0.0, 0.0, math.cos(tilt)]) - away * math.sin(tilt))
        views.append(look_from(eye, target, away))
    return views


def lean(camera: np.ndarray, geom: BoardGeometry, square: str) -> str:
    """Towards which edge of this picture, "top" or "bottom", a piece on the square points its head."""
    x, y, z = geom.square_center(square)
    foot, head = project(camera, [(x, y, z), (x, y, z + 0.04)])
    return "top" if head[1] < foot[1] else "bottom"


def tcp_for_camera(camera: np.ndarray) -> tuple[tuple[float, float, float], tuple[float, float, float, float]]:
    """The tool pose (xyz, quaternion xyzw) that puts the hand camera at this pose."""
    tool = camera @ np.linalg.inv(CAMERA_IN_HAND) @ TCP_IN_HAND
    return tuple(float(v) for v in tool[:3, 3]), _quaternion(tool[:3, :3])


def camera_from_tcp(xyz, quat_xyzw) -> np.ndarray:
    """Where the hand camera is when the tool is at this pose."""
    x, y, z, w = quat_xyzw
    tool = np.eye(4)
    tool[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    tool[:3, 3] = xyz
    return tool @ np.linalg.inv(TCP_IN_HAND) @ CAMERA_IN_HAND


def spot_under(camera: np.ndarray, column: float, row: float, height: float) -> tuple[float, float] | None:
    """Follow the line of sight through a pixel down to a level surface; None if it never gets there."""
    scale = RESOLUTION / 2 / math.tan(math.radians(FIELD_OF_VIEW_DEG / 2))
    ray = camera[:3, :3] @ [(column - RESOLUTION / 2) / scale, (RESOLUTION / 2 - row) / scale, -1.0]
    if ray[2] >= -1e-6:
        return None
    x, y, _ = camera[:3, 3] + ray * (height - camera[2, 3]) / ray[2]
    return float(x), float(y)


def project(camera: np.ndarray, points) -> np.ndarray:
    """Pixels (N, 2) as column, row of world points; nan for points behind the camera."""
    points = np.asarray(points, float)
    seen = (points - camera[:3, 3]) @ camera[:3, :3]
    depth = np.where(seen[:, 2] < -1e-6, -seen[:, 2], np.nan)
    scale = RESOLUTION / 2 / math.tan(math.radians(FIELD_OF_VIEW_DEG / 2))
    return np.column_stack([RESOLUTION / 2 + scale * seen[:, 0] / depth, RESOLUTION / 2 - scale * seen[:, 1] / depth])


def _quaternion(m: np.ndarray) -> tuple[float, float, float, float]:
    """xyzw of a rotation matrix, by the numerically safest of the four formulas."""
    candidates = np.array([1 + m[0, 0] - m[1, 1] - m[2, 2], 1 - m[0, 0] + m[1, 1] - m[2, 2],
                           1 - m[0, 0] - m[1, 1] + m[2, 2], 1 + m[0, 0] + m[1, 1] + m[2, 2]])
    best = int(candidates.argmax())
    s = math.sqrt(candidates[best]) * 2
    if best == 3:
        q = ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4)
    elif best == 0:
        q = (s / 4, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    elif best == 1:
        q = ((m[0, 1] + m[1, 0]) / s, s / 4, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    else:
        q = ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, s / 4, (m[1, 0] - m[0, 1]) / s)
    return tuple(float(v) for v in q)
