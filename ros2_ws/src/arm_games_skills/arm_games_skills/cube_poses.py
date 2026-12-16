"""Where the two arms hold the cube in its cradle. Lengths in metres, frame "world"."""
import math

import numpy as np
from arm_games_common.cradle import AXIS

from .poses import quat_multiply

OTHER = {"left": "right", "right": "left"}
# Tool along -AXIS[side], tool x (closing) along y, tool y (camera side) towards the other arm's face.
_QUAT = {"left": (math.sin(3 * math.pi / 8) * math.sqrt(0.5), math.sin(3 * math.pi / 8) * math.sqrt(0.5),
                  math.cos(3 * math.pi / 8) * math.sqrt(0.5), math.cos(3 * math.pi / 8) * math.sqrt(0.5))}
_QUAT["right"] = quat_multiply((0.0, 0.0, 1.0, 0.0), _QUAT["left"])


def grip_pose(side: str, n: float, m: float = 0.0, lift: float = 0.0):
    """Tool pose n along this side's axis from the cube's centre, shifted m towards the other side's face."""
    xyz = n * AXIS[side] + m * AXIS[OTHER[side]] + np.array([0.0, 0.0, lift])
    return tuple(float(v) for v in xyz), _QUAT[side]


def rolled(quat, angle: float):
    """The same tool direction, rolled about it. Positive is clockwise looking along the tool."""
    return quat_multiply(quat, (0.0, 0.0, math.sin(angle / 2), math.cos(angle / 2)))


def choose_preroll(room_neg: float, room_pos: float, delta: float, margin: float = 0.15) -> float | None:
    """How far to roll before gripping so that rolling by delta afterwards stays within the last joint's limits."""
    quarter = math.pi / 2
    for first in (0.0, quarter, -quarter, 2 * quarter, -2 * quarter):
        if all(-room_neg + margin <= p <= room_pos - margin for p in (first, first + delta)):
            return first
    return None
