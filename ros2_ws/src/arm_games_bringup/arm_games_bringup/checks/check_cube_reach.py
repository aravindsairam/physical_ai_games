"""Every pose the cube moves need is within reach, and both arms fit around the cradle together. No cube."""
import math

from arm_games_common.config import load_config
from arm_games_skills.cube_poses import OTHER, grip_pose, rolled
from arm_games_skills.cube_workcell import add_cube_workcell, make_cube_arms
from arm_games_skills.poses import rotate_vector

from .common import require, run_check

H = math.pi / 2


def body(node):
    cfg = load_config()
    cube, arms = cfg["cube"], make_cube_arms(node)
    add_cube_workcell(node, cfg)
    around_cube, out, lift = cube["size"], cube["standoff"], cube["lift"]

    def step(what, ok):
        print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)
        require(ok, what)

    def go(side, what, pose, linear=True, quat=None):
        step(f"{side}: {what}", arms[side].move_to_pose(pose[0], quat or pose[1], linear=linear))

    for side, arm in arms.items():
        step(f"{side}: ready", arm.move_to_named("ready"))
    for side, arm in arms.items():
        # Regrip: whole cube, every roll it will ever need.
        arm.set_gripper(cube["open_to"])
        go(side, "in front of the cube", grip_pose(side, out), linear=False)
        go(side, "around the cube", grip_pose(side, 0.0))
        arm.set_gripper(around_cube)
        go(side, "lifted", grip_pose(side, 0.0, lift=lift))
        for angle in (H, -2 * H, H):
            before = arm.tcp_pose()
            step(f"{side}: roll {math.degrees(angle):.0f}", arm.roll_tool(angle))
            xyz, quat = arm.tcp_pose()
            expected = rotate_vector(rolled(before[1], angle), (1, 0, 0))
            error = math.degrees(math.acos(min(1.0, sum(a * b for a, b in zip(rotate_vector(quat, (1, 0, 0)), expected)))))
            step(f"{side}: rolled the right way ({error:.2f} deg, {1000 * math.dist(xyz, before[0]):.2f} mm)",
                 error < 2.0 and math.dist(xyz, before[0]) < 0.002)
        step(f"{side}: roll 90", arm.roll_tool(H))
        low = grip_pose(side, 0.0)
        go(side, "down with a finger under the cube", low, quat=rolled(low[1], H))
        arm.set_gripper(cube["open_to"])
        far = grip_pose(side, out)
        go(side, "away", far, quat=rolled(far[1], H))
        step(f"{side}: ready", arm.move_to_named("ready"))
        require(6.2 < sum(arm.roll_room()) < 6.3, "the last joint's range is not what roll_room assumes")
    for side, arm in arms.items():
        holder, other = arms[OTHER[side]], OTHER[side]
        # A turn: the other arm holds the two inner layers while this one rolls the outer layer.
        shift = -cube["hold_shift"]
        for a in (arm, holder):
            a.set_gripper(cube["open_to"])
        go(other, "in front, to hold", grip_pose(other, out, shift), linear=False)
        go(other, "holding", grip_pose(other, cube["hold_n"], shift))
        holder.set_gripper(around_cube)
        go(side, "in front, to turn", grip_pose(side, out), linear=False)
        go(side, "on the outer layer", grip_pose(side, cube["turn_n"]))
        arm.set_gripper(around_cube)
        for angle in (H, -2 * H, H):
            step(f"{side}: turn {math.degrees(angle):.0f}", arm.roll_tool(angle))
            arm.set_gripper(cube["open_to"])
            arm.set_gripper(around_cube)
        go(side, "away", grip_pose(side, out))
        step(f"{side}: ready", arm.move_to_named("ready"))
        go(other, "away", grip_pose(other, out, shift))
        step(f"{other}: ready", holder.move_to_named("ready"))


def main():
    run_check("cube reach", body)
