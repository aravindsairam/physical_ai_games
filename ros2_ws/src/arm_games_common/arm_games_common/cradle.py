"""The V-shaped cradle the cube rests in, for the simulator and for motion planning.

The frame's origin is the centre of the resting cube. The cube stands on an edge, so its
left and right faces look up at 45 degrees, each towards one arm.
"""
import math

import numpy as np

_S = math.sqrt(0.5)
AXIS = {"left": np.array([-_S, 0.0, _S]), "right": np.array([_S, 0.0, _S])}      # out of those two faces
RIB_INNER, RIB_OUTER = 0.020, 0.027             # two ribs, with room for a finger between them
RIB_LENGTH, RIB_THICKNESS = 0.030, 0.008        # up the slope: short enough to leave the outer layers free
STEM_TOP, STEM_WIDTH = -0.070, 0.020


def cradle_boxes(size: float, height: float) -> list[tuple]:
    """Boxes as (size xyz, centre xyz, angle about +y in radians)."""
    boxes, half, width = [], size / 2, RIB_OUTER - RIB_INNER
    for y in (-(RIB_INNER + RIB_OUTER) / 2, (RIB_INNER + RIB_OUTER) / 2):
        for face, along in (("left", "right"), ("right", "left")):
            # Under the face opposite this one, running up from the bottom edge.
            centre = -AXIS[face] * (half + RIB_THICKNESS / 2) + AXIS[along] * (RIB_LENGTH / 2 - half)
            pitch = math.atan2(-AXIS[along][2], AXIS[along][0])
            boxes.append(((RIB_LENGTH, width, RIB_THICKNESS), (centre[0], y, centre[2]), pitch))
        top = -half / _S - RIB_THICKNESS / 2
        boxes.append(((STEM_WIDTH, width, top - STEM_TOP + 0.002), (0.0, y, (top + STEM_TOP - 0.002) / 2), 0.0))
    boxes.append(((0.05, 2 * RIB_OUTER, height + STEM_TOP), (0.0, 0.0, (STEM_TOP - height) / 2), 0.0))
    return boxes
