import math

import pytest
from arm_games_skills.cube_poses import grip_pose, rolled
from arm_games_skills.cube_primitives import DONE, LOST, fetch, regrip, turn_layer
from arm_games_skills.pick_place import NO_REACH, NOTHING, SkillResult
from arm_games_skills.poses import rotate_vector, top_down_quat
from cube_fakes import RIG, two_arms

H = math.pi / 2


def turned(side, quarter, **arms):
    both, log = two_arms(**arms)
    result = turn_layer(both, side, RIG, quarter, arm_layer=lambda: log.append(("world", "arm")),
                        disarm_layer=lambda: log.append(("world", "disarm")))
    return result, log


def regripped(quarter, **left):
    both, log = two_arms(left=left)
    return regrip(both, "left", RIG, quarter), log


def index(log, *start):
    return next(i for i, e in enumerate(log) if e[:len(start)] == start)


def moves(log, name):
    return [e[2:] for e in log if e[:2] == (name, "move")]


def test_turn_holds_before_turning_and_lets_go_after():
    result, log = turned("left", 1)
    assert result == SkillResult(True, DONE)
    assert log[0] == ("world", "arm") and log[-1] == ("world", "disarm")
    roll = index(log, "left", "roll")
    assert index(log, "right", "grip", 0.0) < index(log, "left", "grip", 0.0) < roll
    assert [e[0] for e in log[roll:] if e[1:] == ("grip", RIG.open_to)] == ["left", "right"]


@pytest.mark.parametrize("side, other", [("left", "right"), ("right", "left")])
def test_turn_grips_the_right_layers(side, other):
    _, log = turned(side, 1)
    turner, holder = log[index(log, side, "grip", 0.0) - 1], log[index(log, other, "grip", 0.0) - 1]
    outer, inner = grip_pose(side, RIG.turn_n), grip_pose(other, RIG.hold_n, -RIG.hold_shift)
    assert turner[2:] == (pytest.approx(outer[0]), pytest.approx(outer[1]), True)
    assert holder[2:] == (pytest.approx(inner[0]), pytest.approx(inner[1]), True)


def test_turn_directions():
    for quarter, rolls in ((1, [H]), (-1, [-H]), (2, [-H, math.pi])):           # a half turn starts pre-rolled
        _, log = turned("left", quarter)
        assert [e[2] for e in log if e[1] == "roll"] == pytest.approx(rolls)


def test_turner_backs_out_the_way_it_is_now_rolled():
    _, log = turned("left", 1)
    out = grip_pose("left", RIG.standoff)
    last = moves(log, "left")[-1]
    assert last == (pytest.approx(out[0]), pytest.approx(rolled(out[1], H)), True)


def test_both_arms_end_out_of_the_way():
    _, log = turned("right", -1)
    assert {e[0] for e in log if e[1:] == ("named", "ready")} == {"left", "right"}
    for side in ("left", "right"):
        assert [e for e in log if e[0] == side][-1] == (side, "named", "ready")


@pytest.mark.parametrize("trouble, message", [
    ({"right": {"close_opening": 0.001}}, NOTHING),             # the holder closes on nothing
    ({"left": {"close_opening": 0.040}}, NOTHING),              # the turner is not on the cube's faces
    ({"right": {"fail_on_move": 1}}, NO_REACH),
    ({"right": {"fail_on_move": 2}}, NO_REACH),
    ({"left": {"fail_on_move": 1}}, NO_REACH),
    ({"left": {"fail_on_move": 2}}, NO_REACH),
    ({"left": {"fail_roll": True}}, NO_REACH),
    ({"left": {"room": (0.2, 0.2)}}, NO_REACH),
])
def test_a_failed_turn_lets_go_backs_off_and_locks_the_cube(trouble, message):
    result, log = turned("left", 1, **trouble)
    assert result == SkillResult(False, message)
    assert log[-1] == ("world", "disarm")
    for side in ("left", "right"):
        mine = [e for e in log if e[0] == side]
        assert mine[-1] == (side, "named", "ready")
        closings = [i for i, e in enumerate(mine) if e[1:] == ("grip", 0.0)]
        if closings:
            assert ("grip", RIG.open_to) in [e[1:] for e in mine[closings[-1]:]]


def test_regrip_sequence():
    result, log = regripped(1)
    assert result == SkillResult(True, DONE)
    on, up, out = grip_pose("left", 0.0), grip_pose("left", 0.0, lift=RIG.lift), grip_pose("left", RIG.standoff)
    flat = lambda pose, roll=0.0: (pytest.approx(pose[0]), pytest.approx(rolled(pose[1], roll)))
    assert [e[1:] for e in log if e[0] == "left"] == [
        ("grip", RIG.open_to), ("move", *flat(out), False), ("move", *flat(on), True), ("grip", 0.0),
        ("move", *flat(up), True), ("roll", H), ("move", *flat(on, H), True), ("grip", RIG.open_to),
        ("move", *flat(out, H), True), ("named", "ready")]


def test_regrip_half_turn_starts_pre_rolled():
    _, log = regripped(2)
    assert [e[2] for e in log if e[1] == "roll"] == pytest.approx([-H, math.pi])
    assert moves(log, "left")[1][1] == pytest.approx(rolled(grip_pose("left", 0.0)[1], -H))


def test_regrip_on_nothing_does_not_lift():
    result, log = regripped(1, close_opening=0.001)
    assert result == SkillResult(False, NOTHING)
    assert not [e for e in log if e[1] == "roll"] and log[-1] == ("left", "named", "ready")


def test_a_roll_that_fails_in_the_air_sets_the_cube_down_as_it_was():
    result, log = regripped(1, fail_roll=True)
    assert result == SkillResult(False, NO_REACH)
    after = log[index(log, "left", "roll") + 1:]
    on = grip_pose("left", 0.0)
    assert after[0][1:] == ("move", pytest.approx(on[0]), pytest.approx(on[1]), True)
    assert after[1] == ("left", "grip", RIG.open_to) and after[-1] == ("left", "named", "ready")


def test_regrip_lets_go_even_if_the_way_down_is_refused():
    result, log = regripped(1, fail_on_move=4)
    assert not result.ok
    closed = index(log, "left", "grip", 0.0)
    assert ("left", "grip", RIG.open_to) in log[closed:] and log[-1] == ("left", "named", "ready")


def fetched(**left):
    both, log = two_arms(left=left)
    return fetch(both, RIG), log


def test_fetch_picks_up_from_above_and_sets_down_in_the_cradle():
    result, log = fetched()
    assert result == SkillResult(True, DONE)
    down = pytest.approx(top_down_quat(H))
    spot, above = (-0.18, -0.15, -0.1315), (-0.18, -0.15, pytest.approx(-0.0615))
    on, up, out = grip_pose("left", 0.0), grip_pose("left", 0.0, lift=RIG.lift), grip_pose("left", RIG.standoff)
    flat = lambda pose: (pytest.approx(pose[0]), pytest.approx(pose[1]))
    assert [e[1:] for e in log] == [
        ("grip", RIG.open_to), ("move", above, down, False), ("move", pytest.approx(spot), down, True), ("grip", 0.0),
        ("move", above, down, True), ("move", *flat(up), False), ("move", *flat(on), True), ("grip", RIG.open_to),
        ("move", *flat(out), True), ("named", "ready")]
    assert {e[0] for e in log} == {"left"}


def test_fetch_closes_front_to_back_at_both_ends():
    """The fingers hold the same two faces on the table and in the cradle, so nothing slides while it tilts."""
    for quat in (top_down_quat(H), grip_pose("left", 0.0)[1]):
        assert rotate_vector(quat, (1, 0, 0)) == pytest.approx((0, 1, 0), abs=1e-9)


def test_fetch_of_nothing_goes_home_empty():
    result, log = fetched(close_opening=0.001)
    assert result == SkillResult(False, NOTHING)
    assert log[-1] == ("left", "named", "ready") and len([e for e in log if e[1] == "move"]) == 3


def test_fetch_that_cannot_reach_the_cradle_puts_the_cube_back_on_the_table():
    result, log = fetched(fail_on_move=4)
    assert result == SkillResult(False, NO_REACH)
    closed = index(log, "left", "grip", 0.0)
    after = [e[1:] for e in log[closed + 1:]]
    assert after[2][0] == "move" and after[2][1] == pytest.approx((-0.18, -0.15, -0.1315))
    assert after[3] == ("grip", RIG.open_to) and after[-1] == ("named", "ready")


def test_a_cube_that_slips_out_in_the_air_is_not_done():
    for result, log in (regripped(1, lose_it=True), fetched(lose_it=True)):
        assert result == SkillResult(False, LOST)
        assert log[-1] == ("left", "named", "ready")
