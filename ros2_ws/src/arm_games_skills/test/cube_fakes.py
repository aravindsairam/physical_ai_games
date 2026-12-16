import math

from arm_games_skills.cube_primitives import CubeRig

RIG = CubeRig(size=0.057, lift=0.07, standoff=0.11, turn_n=0.0215, hold_n=-0.005, hold_shift=0.011, open_to=0.078,
              speed=0.5, table_x=-0.18, table_y=-0.15, table_z=-0.1315, table_lift=0.07)


class FakeArm:
    """Same methods as MotionClient; writes to a log shared by both arms."""

    def __init__(self, name, log, *, close_opening=0.0568, fail_on_move=None, fail_roll=False, lose_it=False, room=(math.pi, math.pi)):
        self.name, self.log, self.close_opening = name, log, close_opening
        self.fail_on_move, self.fail_roll, self.room = fail_on_move, fail_roll, room
        self.lose_it = lose_it                  # the cube slips out while it is being moved
        self._moves = 0

    def move_to_pose(self, xyz, quat_xyzw, *, linear=False, speed=0.5):
        self._moves += 1
        self.log.append((self.name, "move", tuple(xyz), tuple(quat_xyzw), linear))
        return self._moves != self.fail_on_move

    def move_to_named(self, name, *, speed=0.5):
        self.log.append((self.name, "named", name))
        return True

    def roll_tool(self, delta_rad, *, speed=0.5):
        self.log.append((self.name, "roll", delta_rad))
        return not self.fail_roll

    def roll_room(self):
        return self.room

    def gripper_opening(self):
        return 0.001 if self.lose_it else self.close_opening

    def set_gripper(self, opening_m):
        self.log.append((self.name, "grip", opening_m))
        return self.close_opening if opening_m == 0.0 else opening_m


def two_arms(left=None, right=None):
    log = []
    return {"left": FakeArm("left", log, **(left or {})), "right": FakeArm("right", log, **(right or {}))}, log
