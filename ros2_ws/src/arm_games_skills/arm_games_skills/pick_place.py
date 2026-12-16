"""Top-down pick and place, reporting only what the robot itself can sense."""
from dataclasses import dataclass

from .poses import top_down_quat

HOLDING, NOTHING, RELEASED, NO_REACH = (
    "holding something", "nothing in the gripper", "released", "arm could not reach")
MIN_HELD_OPENING = 0.004        # a closed gripper measures about 0.001
SLOW = 0.3


@dataclass(frozen=True)
class SkillResult:
    ok: bool
    message: str


def _go_down(motion, xyz, quat, safe_z: float) -> bool:
    """Over the target at safe_z, then straight down. Back at safe_z if the descent fails."""
    above = (xyz[0], xyz[1], safe_z)
    if not motion.move_to_pose(above, quat):
        return False
    if not motion.move_to_pose(xyz, quat, linear=True, speed=SLOW):
        motion.move_to_pose(above, quat, linear=True)
        return False
    return True


def _rise(motion, xyz, quat, safe_z: float) -> bool:
    """Straight up, or by any path if the straight one is refused."""
    above = (xyz[0], xyz[1], safe_z)
    return motion.move_to_pose(above, quat, linear=True) or motion.move_to_pose(above, quat)


def pick_at(motion, xyz_grip, *, open_to: float, safe_z: float, yaw: float = 0.0) -> SkillResult:
    quat = top_down_quat(yaw)
    motion.set_gripper(open_to)
    if not _go_down(motion, xyz_grip, quat, safe_z):
        return SkillResult(False, NO_REACH)
    held = motion.set_gripper(0.0) >= MIN_HELD_OPENING
    if not _rise(motion, xyz_grip, quat, safe_z):
        motion.set_gripper(open_to)             # still down there: let go, so nothing is held
        return SkillResult(False, NO_REACH)
    return SkillResult(True, HOLDING) if held else SkillResult(False, NOTHING)


def place_at(motion, xyz_release, *, open_to: float, safe_z: float, yaw: float = 0.0) -> SkillResult:
    """Fails only while the object is still held; once released it counts as placed."""
    quat = top_down_quat(yaw)
    if not _go_down(motion, xyz_release, quat, safe_z):
        return SkillResult(False, NO_REACH)
    motion.set_gripper(open_to)
    _rise(motion, xyz_release, quat, safe_z)
    return SkillResult(True, RELEASED)
