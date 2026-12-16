import math

import numpy as np
import pytest
from arm_games_common.cradle import AXIS
from arm_games_common.cube_model import COLOUR_OF_FACE, FACE_NORMAL
from arm_games_skills.cube_orientation import SIDES, Orientation

OUT = {"left": AXIS["left"], "right": AXIS["right"], "front": np.array([0, -1, 0]), "back": np.array([0, 1, 0]),
       "below_left": -AXIS["right"], "below_right": -AXIS["left"]}
START = ("white", "red")


def lying(rotation):
    """What colour really points each way for a cube with this world-from-cube rotation."""
    return {side: COLOUR_OF_FACE[max(FACE_NORMAL, key=lambda f: float(rotation @ FACE_NORMAL[f] @ out))]
            for side, out in OUT.items()}


def about(axis, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    x, y, z = axis
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def resting():
    return about((0, 1, 0), -45)


def sides(orientation):
    return {side: orientation.colour_at(side) for side in SIDES}


def test_two_colours_fix_the_rest():
    assert sides(Orientation.from_colours(*START)) == lying(resting())


def test_regrips_match_a_real_rotation():
    """Walk through every way the cube can lie, comparing with rotated face normals."""
    frontier, seen = [(Orientation.from_colours(*START), resting())], set()
    while frontier:
        known, rotation = frontier.pop()
        key = (known.colour_at("left"), known.colour_at("right"))
        if key in seen:
            continue
        seen.add(key)
        assert sides(known) == lying(rotation)
        assert sides(Orientation.from_colours(*key)) == sides(known)
        for arm in AXIS:
            for quarter in (1, -1, 2):
                # Clockwise looking at a face is a negative turn about the axis out of it.
                frontier.append((known.after_regrip(arm, quarter), about(AXIS[arm], -90 * quarter) @ rotation))
    assert len(seen) == 24


def test_one_regrip_at_most_brings_any_colour_to_an_arm():
    for left in COLOUR_OF_FACE.values():
        for right in COLOUR_OF_FACE.values():
            try:
                start = Orientation.from_colours(left, right)
            except ValueError:
                continue
            for colour in COLOUR_OF_FACE.values():
                regrips, side = start.plan(colour)
                assert len(regrips) <= 1
                end = start
                for arm, quarter in regrips:
                    end = end.after_regrip(arm, quarter)
                assert side in AXIS and end.colour_at(side) == colour == colour and end.side_of(colour) == side


def test_no_regrip_when_the_colour_is_already_there():
    start = Orientation.from_colours(*START)
    assert start.plan("white") == ([], "left") and start.plan("red") == ([], "right")


@pytest.mark.parametrize("left, right", [("white", "yellow"), ("red", "red"), ("green", "blue"), ("pink", "red")])
def test_impossible_pairs_are_refused(left, right):
    with pytest.raises(ValueError):
        Orientation.from_colours(left, right)
