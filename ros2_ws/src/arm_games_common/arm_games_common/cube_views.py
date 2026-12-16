"""Where each hand camera goes to look at a face of the cube in its cradle.

Left and right are seen square on, by the arm on that side. Front and back are seen from as far
round as the arms reach, with the neighbouring upper face also in view. In every picture the
face stands upright, with a known neighbour above it.
"""
from dataclasses import dataclass

import numpy as np

from .cradle import AXIS
from .hand_camera import RESOLUTION, look_from

DISTANCE = 0.20
CROP = 560                      # the middle pixels that are kept, so that the cube fills the picture


@dataclass(frozen=True)
class View:
    arm: str
    camera: np.ndarray          # world pose, as in hand_camera
    half_turn: bool             # the hand only gets there upside down; the picture is turned afterwards
    above: str                  # which neighbour is above the face in the finished picture


def _view(arm: str, direction, above: str, half_turn: bool) -> View:
    direction = np.array(direction, float) / np.linalg.norm(direction)
    up = -AXIS[above] if half_turn else AXIS[above]
    return View(arm, look_from(direction * DISTANCE, (0, 0, 0), up), half_turn, above)


_OBLIQUE = (0.5, np.sqrt(0.75), np.tan(np.radians(20)))          # 30 degrees round from square on, and from above
VIEWS = {
    "left": _view("left", AXIS["left"], "right", False),
    "right": _view("right", AXIS["right"], "left", False),
    "front": _view("left", (-_OBLIQUE[0], -_OBLIQUE[1], _OBLIQUE[2]), "left", True),
    "back": _view("right", (_OBLIQUE[0], _OBLIQUE[1], _OBLIQUE[2]), "right", True),
}


def upright(where: str, picture: np.ndarray) -> np.ndarray:
    """The raw camera picture cropped to the cube, enlarged, and turned so the face stands upright."""
    import cv2

    edge = (RESOLUTION - CROP) // 2
    middle = picture[edge:edge + CROP, edge:edge + CROP]
    if VIEWS[where].half_turn:
        middle = middle[::-1, ::-1]
    return cv2.resize(middle, (RESOLUTION, RESOLUTION), interpolation=cv2.INTER_CUBIC)
