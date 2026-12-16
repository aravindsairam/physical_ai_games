import numpy as np
import pytest
from arm_games_agent.cube_picture_audit import name_colour, read_upright, sticker_pixels, true_rows
from arm_games_common.cube_model import SOLVED, turn
from arm_games_common.cube_views import VIEWS

BGR = {"white": (235, 235, 235), "red": (20, 12, 170), "green": (60, 140, 10), "yellow": (10, 190, 235),
       "orange": (15, 95, 235), "blue": (170, 60, 10)}


def test_names_the_six_colours_also_in_the_shade():
    for name, colour in BGR.items():
        for light in (1.0, 0.6):
            assert name_colour(np.array(colour) * light) == name


@pytest.mark.parametrize("where", VIEWS)
def test_reads_what_is_painted_at_the_stickers(where):
    names = [["white", "red", "green"], ["yellow", "orange", "blue"], ["red", "white", "orange"]]
    picture = np.zeros((1024, 1024, 3), np.uint8)
    for line, row in zip(sticker_pixels(where, 0.057), names):
        for (x, y), name in zip(line, row):
            picture[int(y) - 30:int(y) + 30, int(x) - 30:int(x) + 30] = BGR[name]
    assert read_upright(picture, where, 0.057) == names


def test_true_rows_of_the_resting_cube():
    assert true_rows(SOLVED, "left", 0, 0) == [["white"] * 3] * 3
    assert true_rows(SOLVED, "right", 0, 0) == [["red"] * 3] * 3
    assert true_rows(SOLVED, "front", 0, 0) == [["green"] * 3] * 3
    assert true_rows(SOLVED, "left", 1, 0) == [["yellow"] * 3] * 3       # the right arm's half turn swaps left with its opposite
    assert true_rows(SOLVED, "right", 0, 1) == [["orange"] * 3] * 3
    assert true_rows(SOLVED, "front", 1, 1) == [["green"] * 3] * 3       # swapped twice


def test_true_rows_stand_upright():
    """After U, the front's row next to white shows red; white is above the front face."""
    assert true_rows(turn(SOLVED, "U"), "front", 0, 0) == [["red"] * 3, ["green"] * 3, ["green"] * 3]
    # Red's neighbour above it is white, so the same turn shows in its first row too.
    assert true_rows(turn(SOLVED, "U"), "right", 0, 0) == [["blue"] * 3, ["red"] * 3, ["red"] * 3]
