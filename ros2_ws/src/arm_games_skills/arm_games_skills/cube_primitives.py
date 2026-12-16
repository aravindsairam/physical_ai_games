"""What the arms do with the cube: fetch it from the table, turn one layer, regrip the whole cube.

The cube's place is fixed calibration: its mark on the table, and the cradle, which centres it. Results say only what the
robot itself senses.
"""
import math
from dataclasses import dataclass, fields

from .cube_poses import OTHER, choose_preroll, grip_pose, rolled
from .pick_place import NO_REACH, NOTHING, SkillResult
from .poses import top_down_quat

DONE, LOST = "done", "the cube slipped out of the gripper"
GRIP_TOLERANCE = 0.004          # a good grip measures the cube's width, give or take this


@dataclass(frozen=True)
class CubeRig:
    size: float
    lift: float
    standoff: float
    turn_n: float
    hold_n: float
    hold_shift: float
    open_to: float
    speed: float
    table_x: float                              # the middle of the cube when it lies on its mark on the table
    table_y: float
    table_z: float
    table_lift: float

    @classmethod
    def from_config(cls, cfg: dict) -> "CubeRig":
        cube = cfg["cube"]
        x, y = cube["table_spot"]
        known = {**cube, "table_x": x, "table_y": y, "table_z": cube["size"] / 2 - cube["cradle_height"]}
        return cls(**{f.name: known[f.name] for f in fields(cls)})


class _Trouble(Exception):
    """Carries the message for the result."""


def _must(ok: bool) -> None:
    if not ok:
        raise _Trouble(NO_REACH)


def _close(arm, rig: CubeRig) -> None:
    if abs(arm.set_gripper(0.0) - rig.size) > GRIP_TOLERANCE:
        raise _Trouble(NOTHING)


def _still_held(arm, rig: CubeRig) -> None:
    if abs(arm.gripper_opening() - rig.size) > GRIP_TOLERANCE:
        raise _Trouble(LOST)


class _Grip:
    """One arm's hold on the cube: from in front of it, onto it, and off again."""

    def __init__(self, arm, side: str, rig: CubeRig, n: float, shift: float = 0.0, roll: float = 0.0):
        """roll is how much the gripper will turn once it has closed."""
        self._arm, self._side, self._rig, self._n, self._shift = arm, side, rig, n, shift
        self._roll, self._rolled = roll, 0.0
        self._near = False

    def _pose(self, n: float, lift: float = 0.0):
        xyz, quat = grip_pose(self._side, n, self._shift, lift)
        return xyz, rolled(quat, self._rolled)

    def _line(self, n: float, lift: float = 0.0) -> bool:
        return self._arm.move_to_pose(*self._pose(n, lift), linear=True, speed=self._rig.speed)

    def _turn(self, angle: float) -> None:
        _must(self._arm.roll_tool(angle, speed=self._rig.speed))
        self._rolled += angle

    def take(self) -> None:
        rig = self._rig
        self._arm.set_gripper(rig.open_to)
        _must(self._arm.move_to_pose(*self._pose(rig.standoff), speed=rig.speed))
        if self._roll:
            first = choose_preroll(*self._arm.roll_room(), self._roll)
            _must(first is not None)
            if first:
                self._turn(first)
        self._near = True
        _must(self._line(self._n))
        _close(self._arm, rig)

    def bring(self) -> None:
        """Come in above the cradle with the cube already in the gripper."""
        _must(self._arm.move_to_pose(*self._pose(self._n, self._rig.lift), speed=self._rig.speed))
        self._near = True

    def roll(self) -> None:
        self._turn(self._roll)

    def raise_cube(self) -> None:
        _must(self._line(self._n, self._rig.lift))

    def lower_cube(self) -> None:
        _still_held(self._arm, self._rig)
        _must(self._line(self._n))

    def leave(self) -> None:
        """Let go and get out of the way, whatever happened before."""
        self._arm.set_gripper(self._rig.open_to)
        if self._near:
            self._line(self._rig.standoff)
        self._arm.move_to_named("ready", speed=self._rig.speed)


def turn_layer(arms: dict, side: str, rig: CubeRig, quarter: int, *, arm_layer, disarm_layer) -> SkillResult:
    """Turn the layer towards one arm, clockwise looking at it, while the other arm holds the other two."""
    other = OTHER[side]
    holder = _Grip(arms[other], other, rig, rig.hold_n, -rig.hold_shift)
    turner = _Grip(arms[side], side, rig, rig.turn_n, roll=quarter * math.pi / 2)
    arm_layer()
    result = SkillResult(True, DONE)
    try:
        try:
            holder.take()
            turner.take()
            turner.roll()
        except _Trouble as trouble:
            result = SkillResult(False, str(trouble))
        turner.leave()
        holder.leave()
    finally:
        disarm_layer()                          # a layer left free would block every later turn
    return result


def regrip(arms: dict, side: str, rig: CubeRig, quarter: int) -> SkillResult:
    """Lift the whole cube, roll it clockwise looking at this arm's face, and set it back in the cradle."""
    grip = _Grip(arms[side], side, rig, 0.0, roll=quarter * math.pi / 2)
    result, lifted = SkillResult(True, DONE), False
    try:
        grip.take()
        lifted = True
        grip.raise_cube()
        grip.roll()
        grip.lower_cube()
        lifted = False
    except _Trouble as trouble:
        result = SkillResult(False, str(trouble))
        if lifted:
            try:
                grip.lower_cube()
            except _Trouble:
                pass                            # nothing better is left than letting go
    grip.leave()
    return result


def fetch(arms: dict, rig: CubeRig) -> SkillResult:
    """The left arm picks the cube up from its mark on the table and sets it down in the cradle."""
    arm, down = arms["left"], top_down_quat(math.pi / 2)
    spot, above = ((rig.table_x, rig.table_y, rig.table_z + up) for up in (0.0, rig.table_lift))

    def go(xyz, linear=True) -> bool:
        return arm.move_to_pose(xyz, down, linear=linear, speed=rig.speed)

    grip, result = _Grip(arm, "left", rig, 0.0), SkillResult(True, DONE)
    low = holding = False
    try:
        arm.set_gripper(rig.open_to)
        _must(go(above, linear=False))
        low = True
        _must(go(spot))
        _close(arm, rig)
        holding = True
        _must(go(above))
        grip.bring()
        low = False                             # from here it ends in the cradle, whatever happens
        grip.lower_cube()
    except _Trouble as trouble:
        result = SkillResult(False, str(trouble))
        if low:
            if holding:
                go(spot)
            arm.set_gripper(rig.open_to)
            go(above)
    grip.leave()
    return result
