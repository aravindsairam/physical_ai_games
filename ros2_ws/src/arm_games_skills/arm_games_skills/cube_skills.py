"""Cube robot skills.

The robot knows where the cradle is. It learns which colour faces which way only from what it
is told, and follows that through its own moves.
"""
from arm_games_common.cube_model import FACE_OF_COLOUR
from arm_games_common.cube_views import VIEWS
from arm_games_common.hand_camera import tcp_for_camera

from .cube_orientation import Orientation
from .cube_poses import OTHER
from .cube_primitives import DONE, CubeRig, fetch, regrip, turn_layer
from .pick_place import NO_REACH, NOTHING, SkillResult

HOME, LOOKING, UNDERSTOOD = "home", "looking", "understood"
UNKNOWN_COLOUR, UNKNOWN_DIRECTION, UNKNOWN_ARM, UNKNOWN_VIEW = (
    "unknown colour", "unknown direction", "unknown arm", "unknown view")
CANNOT_TOUCH = "those two faces cannot touch"
TELL_ME_FIRST = "tell me first which colours are on the left and the right"
QUARTERS = {"cw": 1, "ccw": -1, "half": 2}


def _in(value, known) -> bool:
    return isinstance(value, str) and value in known


class CubeSkills:
    SKILLS = ("home", "look_at", "fetch_cube", "know_cube", "roll_cube", "turn_face", "reset")

    def __init__(self, arms: dict, rig: CubeRig, *, mechanism):
        """mechanism(name, **args) frees and locks a layer of the simulated cube; see the design's section 10.1."""
        self._arms, self._rig, self._mechanism = arms, rig, mechanism
        self._known: Orientation | None = None

    def home(self) -> SkillResult:
        ok = [arm.move_to_named("ready", speed=self._rig.speed) for arm in self._arms.values()]
        return SkillResult(True, HOME) if all(ok) else SkillResult(False, NO_REACH)

    def reset(self) -> SkillResult:
        """After someone put the cube back: it may lie differently now."""
        self._known = None
        for arm in self._arms.values():
            arm.set_gripper(self._rig.open_to)
        return self.home()

    def look_at(self, where: str) -> SkillResult:
        """Hold one hand's camera up to a side of the cube, with the other arm out of the picture."""
        if not _in(where, VIEWS):
            return SkillResult(False, UNKNOWN_VIEW)
        view = VIEWS[where]
        ok = (self._arms[OTHER[view.arm]].move_to_named("ready", speed=self._rig.speed)
              and self._arms[view.arm].move_to_pose(*tcp_for_camera(view.camera), speed=self._rig.speed))
        return SkillResult(True, LOOKING) if ok else SkillResult(False, NO_REACH)

    def fetch_cube(self) -> SkillResult:
        """From its mark on the table into the cradle."""
        self._known = None
        return fetch(self._arms, self._rig)

    def know_cube(self, left: str, right: str) -> SkillResult:
        if not (_in(left, FACE_OF_COLOUR) and _in(right, FACE_OF_COLOUR)):
            return SkillResult(False, UNKNOWN_COLOUR)
        try:
            self._known = Orientation.from_colours(left, right)
        except ValueError:
            return SkillResult(False, CANNOT_TOUCH)
        return SkillResult(True, UNDERSTOOD)

    def roll_cube(self, arm: str, direction: str) -> SkillResult:
        if not _in(arm, OTHER):
            return SkillResult(False, UNKNOWN_ARM)
        if not _in(direction, QUARTERS):
            return SkillResult(False, UNKNOWN_DIRECTION)
        result = self._regrip(arm, QUARTERS[direction])
        return self._done() if result.ok else result

    def turn_face(self, colour: str, direction: str) -> SkillResult:
        if not _in(colour, FACE_OF_COLOUR):
            return SkillResult(False, UNKNOWN_COLOUR)
        if not _in(direction, QUARTERS):
            return SkillResult(False, UNKNOWN_DIRECTION)
        if self._known is None:
            return SkillResult(False, TELL_ME_FIRST)
        regrips, side = self._known.plan(colour)
        for arm, quarter in regrips:
            result = self._regrip(arm, quarter)
            if not result.ok:
                return result
        result = turn_layer(self._arms, side, self._rig, QUARTERS[direction],
                            arm_layer=lambda: self._mechanism("arm_layer", side=side),
                            disarm_layer=lambda: self._mechanism("disarm_layer"))
        return self._done() if result.ok else result

    def _regrip(self, arm: str, quarter: int) -> SkillResult:
        result = regrip(self._arms, arm, self._rig, quarter)
        if result.ok:
            self._known = self._known and self._known.after_regrip(arm, quarter)
        elif result.message != NOTHING:         # "nothing" means the cube never left the cradle
            self._known = None
        return result

    def _done(self) -> SkillResult:
        if self._known is None:
            return SkillResult(True, DONE)
        left, right = self._known.colour_at("left"), self._known.colour_at("right")
        return SkillResult(True, f"{DONE}, {left} is on the left and {right} on the right")
