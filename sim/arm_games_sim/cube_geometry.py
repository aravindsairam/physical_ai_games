"""Where every sticker sits, for the cube as one body and for the cube with one layer free.

Places are on a -1..1 grid, one step per small cube. A freed layer is always modelled as the
top (+z) layer of its own frame; to_layer_frame says how that frame sits in the cube.
"""
import math
from itertools import product

import numpy as np
from arm_games_common.cube_model import FACE_NORMAL, FACES, facelet_positions

STICKER_RGB = {"U": (0.95, 0.95, 0.95), "R": (0.72, 0.02, 0.04), "F": (0.0, 0.50, 0.20),
               "D": (1.0, 0.80, 0.0), "L": (0.90, 0.15, 0.0), "B": (0.0, 0.20, 0.70)}
_S = math.sqrt(0.5)
# The cube at rest in the cradle: up face to the left arm, right face to the right arm, front face to the front.
RESTING = np.array([[_S, 0.0, -_S], [0.0, 1.0, 0.0], [_S, 0.0, _S]])


def cubie_grid() -> list[tuple[int, int, int]]:
    return [p for p in product((-1, 0, 1), repeat=3) if p != (0, 0, 0)]


def face_towards(rotation, direction) -> str:
    """The face that points closest to a world direction, for this world-from-cube rotation."""
    return max(FACES, key=lambda f: float(np.dot(np.asarray(rotation) @ FACE_NORMAL[f], direction)))


def to_layer_frame(face: str) -> np.ndarray:
    """Cube-from-layer rotation: takes +z to the face's outward direction."""
    z = np.array(FACE_NORMAL[face])
    x = np.array((1, 0, 0) if z[0] == 0 else (0, 1, 0))
    return np.column_stack([x, np.cross(z, x), z])


def whole_stickers(state: str) -> list[tuple]:
    """(small cube, outward direction, letter) for all 54."""
    return [(p, n, letter) for (p, n), letter in zip(facelet_positions(), state)]


def _in_layer_frame(state: str, face: str) -> list[tuple]:
    back = to_layer_frame(face).T
    return [(tuple(int(v) for v in back @ p), tuple(int(v) for v in back @ n), letter)
            for p, n, letter in whole_stickers(state)]


def layer_stickers(state: str, face: str) -> list[tuple]:
    return sorted(s for s in _in_layer_frame(state, face) if s[0][2] == 1)


def rest_stickers(state: str, face: str) -> list[tuple]:
    return sorted(s for s in _in_layer_frame(state, face) if s[0][2] < 1)


def nearest_quarter(angle_deg: float) -> int:
    return math.floor(angle_deg / 90 + 0.5)


def quarters_clockwise(hinge_deg: float) -> int:
    """The hinge turns about the outward direction, so clockwise seen from outside is negative."""
    return nearest_quarter(-hinge_deg)


def hinge_angle(rest, layer, previous: float = 0.0) -> float:
    """Degrees the layer is turned about the shared +z, counted on from the previous angle."""
    relative = np.asarray(rest).T @ np.asarray(layer)
    angle = math.degrees(math.atan2(relative[1, 0], relative[0, 0]))
    return angle + 360 * round((previous - angle) / 360)
