from arm_games_skills.pick_place import *
from fakes import FakeMotion

P, SAFE = (0.25, -0.10, 0.015), 0.16

def test_pick_sequence():
    m = FakeMotion(close_opening=0.028)
    assert pick_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(True, HOLDING)
    assert m.calls == [("grip", 0.05), ("move", (0.25, -0.10, 0.16), False),
                       ("move", (0.25, -0.10, 0.015), True), ("grip", 0.0),
                       ("move", (0.25, -0.10, 0.16), True)]

def test_pick_closes_on_nothing():
    m = FakeMotion(close_opening=0.0)
    assert pick_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(False, NOTHING)
    assert m.calls[-1] == ("move", (0.25, -0.10, 0.16), True)

def test_pick_unreachable_returns_to_safe_height():
    m = FakeMotion(fail_on_move=2)
    assert pick_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(False, NO_REACH)
    assert ("grip", 0.0) not in m.calls
    assert m.calls[-1] == ("move", (0.25, -0.10, 0.16), True)

def test_place_sequence():
    m = FakeMotion()
    assert place_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(True, RELEASED)
    assert m.calls == [("move", (0.25, -0.10, 0.16), False), ("move", (0.25, -0.10, 0.015), True),
                       ("grip", 0.05), ("move", (0.25, -0.10, 0.16), True)]

def test_place_unreachable_keeps_gripper_closed():
    m = FakeMotion(fail_on_move=2)
    assert place_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(False, NO_REACH)
    assert all(c[0] != "grip" for c in m.calls)

def test_place_that_cannot_get_above_the_target_does_not_open():
    m = FakeMotion(fail_on_move=1)
    assert place_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(False, NO_REACH)
    assert all(c[0] != "grip" for c in m.calls)
    assert len([c for c in m.calls if not c[-1]]) == 1      # never descends

def test_pick_that_cannot_rise_lets_go_again():
    m = FakeMotion(close_opening=0.028, fail_on_move=3)
    m.fail_moves = {3, 4}                       # the lift and its retry
    assert pick_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(False, NO_REACH)
    assert m.calls[-1] == ("grip", 0.05)        # the piece is back where it was, so nothing is held

def test_place_that_cannot_rise_has_still_released():
    m = FakeMotion()
    m.fail_moves = {3, 4}
    assert place_at(m, P, open_to=0.05, safe_z=SAFE) == SkillResult(True, RELEASED)
