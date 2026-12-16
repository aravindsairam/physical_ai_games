"""Do the hand cameras' pictures show the cube as it is? Reads stickers by sampling colours.

For free checks only, against the simulator's truth. Claude never gets any of this; it uses its own eyes.
"""
import colorsys

import cv2
import numpy as np
from arm_games_common.cradle import AXIS
from arm_games_common.cube_model import COLOUR_OF_FACE, facelet_positions
from arm_games_common.cube_views import CROP, VIEWS, upright
from arm_games_common.hand_camera import RESOLUTION, project

NORMAL = {"left": AXIS["left"], "right": AXIS["right"], "front": np.array([0.0, -1.0, 0.0]),
          "back": np.array([0.0, 1.0, 0.0])}
HUES = {"red": (0, 14), "orange": (14, 40), "yellow": (40, 75), "green": (90, 170), "blue": (190, 260)}


def sticker_pixels(where: str, size: float) -> np.ndarray:
    """(3, 3, 2) column and row of each sticker's middle in the picture Claude gets."""
    view, n = VIEWS[where], NORMAL[where]
    above, half, third = NORMAL[view.above], size / 2, size / 3
    right = np.cross(-n, above)
    points = [n * half + above * third * (1 - r) + right * third * (c - 1) for r in range(3) for c in range(3)]
    centre = (RESOLUTION - 1) / 2
    off = project(view.camera, points) - centre
    return ((-off if view.half_turn else off) * RESOLUTION / CROP + centre).reshape(3, 3, 2)


def name_colour(bgr) -> str:
    b, g, r = (float(v) / 255 for v in bgr)
    hue, saturation, _ = colorsys.rgb_to_hsv(r, g, b)
    if saturation < 0.25:
        return "white"
    hue = hue * 360 if hue * 360 < 330 else 0.0
    return min(HUES, key=lambda name: max(HUES[name][0] - hue, hue - HUES[name][1], 0))


def read_upright(picture: np.ndarray, where: str, size: float) -> list[list[str]]:
    """Rows of colour names, from a picture as Claude gets it."""
    rows = []
    for line in sticker_pixels(where, size):
        rows.append([name_colour(np.median(picture[int(y) - 12:int(y) + 13, int(x) - 12:int(x) + 13].reshape(-1, 3), axis=0))
                     for x, y in line])
    return rows


def read_face(png: bytes, where: str, size: float) -> list[list[str]]:
    """The same from the raw camera picture."""
    return read_upright(upright(where, cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)), where, size)


def true_rows(facelets: str, where: str, right_rolls: int, left_rolls: int) -> list[list[str]]:
    """What a perfect eye sees there, for a cube set down at rest and then rolled by half turns."""
    s = np.sqrt(0.5)
    resting = np.array([[s, 0, -s], [0, 1, 0], [s, 0, s]])
    half_turn = {side: 2 * np.outer(axis, axis) - np.eye(3) for side, axis in AXIS.items()}
    pose = resting
    for side, count in (("right", right_rolls), ("left", left_rolls)):
        if count % 2:
            pose = half_turn[side] @ pose
    n = NORMAL[where]
    above = NORMAL[VIEWS[where].above]
    right = np.cross(-n, above)
    spots = {tuple(np.rint(np.concatenate([pose @ p, pose @ d]) * 1000).astype(int)): COLOUR_OF_FACE[letter]
             for (p, d), letter in zip(facelet_positions(), facelets)}
    place = lambda r, c: tuple(np.rint(np.concatenate([n + above * (1 - r) + right * (c - 1), n]) * 1000).astype(int))
    return [[spots[place(r, c)] for c in range(3)] for r in range(3)]
