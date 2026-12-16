import pathlib

import arm_games_skills
import pytest
from arm_games_common.cube_views import VIEWS
from arm_games_common.hand_camera import tcp_for_camera
from arm_games_skills import cube_skills
from arm_games_skills.cube_primitives import DONE
from arm_games_skills.cube_skills import (CANNOT_TOUCH, LOOKING, TELL_ME_FIRST, UNDERSTOOD, UNKNOWN_ARM,
                                          UNKNOWN_COLOUR, UNKNOWN_DIRECTION, UNKNOWN_VIEW, CubeSkills)
from arm_games_skills.pick_place import NO_REACH, NOTHING, SkillResult
from cube_fakes import RIG, two_arms


class Moves:
    """Stands in for the primitives, which have their own tests."""

    def __init__(self, monkeypatch):
        self.calls, self.results = [], []
        monkeypatch.setattr(cube_skills, "regrip", self.regrip)
        monkeypatch.setattr(cube_skills, "turn_layer", self.turn_layer)
        monkeypatch.setattr(cube_skills, "fetch", self.fetch)

    def _next(self):
        return self.results.pop(0) if self.results else SkillResult(True, DONE)

    def regrip(self, arms, side, rig, quarter):
        self.calls.append(("regrip", side, quarter))
        return self._next()

    def fetch(self, arms, rig):
        self.calls.append(("fetch",))
        return self._next()

    def turn_layer(self, arms, side, rig, quarter, *, arm_layer, disarm_layer):
        arm_layer(), disarm_layer()
        self.calls.append(("turn", side, quarter))
        return self._next()


@pytest.fixture
def bench(monkeypatch):
    arms, log = two_arms()
    sent = []
    moves = Moves(monkeypatch)
    skills = CubeSkills(arms, RIG, mechanism=lambda name, **args: sent.append((name, args)))
    moves.sent, moves.log, moves.arms = sent, log, arms
    return skills, moves


def known(skills):
    assert skills.know_cube("white", "red") == SkillResult(True, UNDERSTOOD)


def test_turn_a_face_that_is_already_up(bench):
    skills, moves = bench
    known(skills)
    assert skills.turn_face("red", "ccw") == SkillResult(True, "done, white is on the left and red on the right")
    assert moves.calls == [("turn", "right", -1)]
    assert moves.sent == [("arm_layer", {"side": "right"}), ("disarm_layer", {})]


def test_turn_a_face_that_needs_a_regrip(bench):
    skills, moves = bench
    known(skills)
    result = skills.turn_face("green", "half")
    assert [c[0] for c in moves.calls] == ["regrip", "turn"] and moves.calls[1][2] == 2
    assert result.ok and ("green is on the left" in result.message or "green on the right" in result.message)
    # It remembers the new way the cube lies.
    moves.calls.clear()
    skills.turn_face("green", "cw")
    assert [c[0] for c in moves.calls] == ["turn"]


def test_the_robot_must_be_told_first(bench):
    skills, moves = bench
    assert skills.turn_face("red", "cw") == SkillResult(False, TELL_ME_FIRST)
    known(skills)
    skills.reset()
    assert skills.turn_face("red", "cw") == SkillResult(False, TELL_ME_FIRST)
    assert moves.calls == []


def test_bad_arguments_do_not_move(bench):
    skills, moves = bench
    known(skills)
    assert skills.turn_face("purple", "cw") == SkillResult(False, UNKNOWN_COLOUR)
    assert skills.turn_face("red", "sideways") == SkillResult(False, UNKNOWN_DIRECTION)
    assert skills.roll_cube("middle", "cw") == SkillResult(False, UNKNOWN_ARM)
    assert skills.roll_cube("left", "up") == SkillResult(False, UNKNOWN_DIRECTION)
    assert skills.look_at("below") == SkillResult(False, UNKNOWN_VIEW)
    assert skills.know_cube("white", "yellow") == SkillResult(False, CANNOT_TOUCH)
    assert skills.know_cube("white", "purple") == SkillResult(False, UNKNOWN_COLOUR)
    assert moves.calls == [] and moves.log == []


@pytest.mark.parametrize("odd", [None, 3, ["red"], {"a": 1}])
def test_odd_types_are_refused_too(bench, odd):
    skills, moves = bench
    known(skills)
    for call in (lambda: skills.turn_face(odd, "cw"), lambda: skills.turn_face("red", odd), lambda: skills.look_at(odd),
                 lambda: skills.roll_cube(odd, "cw"), lambda: skills.know_cube(odd, "red")):
        assert not call().ok
    assert moves.calls == [] and moves.log == []


def test_a_wrong_word_about_the_cube_keeps_what_was_known(bench):
    skills, moves = bench
    known(skills)
    skills.know_cube("red", "red")
    assert skills.turn_face("red", "cw").ok


def test_roll_cube_works_without_knowing_the_colours(bench):
    skills, moves = bench
    assert skills.roll_cube("left", "half") == SkillResult(True, DONE)
    assert moves.calls == [("regrip", "left", 2)]


def test_roll_cube_is_followed(bench):
    skills, moves = bench
    known(skills)
    assert skills.roll_cube("left", "half").message == "done, white is on the left and orange on the right"


def test_a_failed_regrip_stops_the_turn(bench):
    skills, moves = bench
    known(skills)
    moves.results = [SkillResult(False, NOTHING)]
    assert skills.turn_face("green", "cw") == SkillResult(False, NOTHING)
    assert [c[0] for c in moves.calls] == ["regrip"]


def test_after_a_failed_motion_the_robot_no_longer_trusts_itself(bench):
    """A regrip that broke off may have left the cube either way."""
    skills, moves = bench
    known(skills)
    moves.results = [SkillResult(False, NO_REACH)]
    skills.roll_cube("left", "cw")
    assert skills.turn_face("red", "cw") == SkillResult(False, TELL_ME_FIRST)


@pytest.mark.parametrize("where", VIEWS)
def test_look_at(bench, where):
    skills, moves = bench
    assert skills.look_at(where) == SkillResult(True, LOOKING)
    arm = VIEWS[where].arm
    other = {"left": "right", "right": "left"}[arm]
    xyz, quat = tcp_for_camera(VIEWS[where].camera)
    assert moves.log == [(other, "named", "ready"), (arm, "move", pytest.approx(xyz), pytest.approx(quat), False)]


def test_home(bench):
    skills, moves = bench
    assert skills.home().ok
    assert moves.log == [("left", "named", "ready"), ("right", "named", "ready")]


def test_cube_skills_never_touch_what_the_simulator_knows():
    root = pathlib.Path(arm_games_skills.__file__).parent
    forbidden = ("facelets", "hinge_deg", "set_cube", "spin_layer", "reset_cube", "objects(", "world_client")
    for name in ("cube_orientation.py", "cube_poses.py", "cube_primitives.py", "cube_skills.py", "cube_workcell.py"):
        text = (root / name).read_text()
        assert not [word for word in forbidden if word in text], name


def test_fetch_cube(bench):
    skills, moves = bench
    known(skills)
    assert skills.fetch_cube() == SkillResult(True, DONE)
    assert moves.calls == [("fetch",)]
    assert skills.turn_face("red", "cw") == SkillResult(False, TELL_ME_FIRST)       # it was lying differently before
