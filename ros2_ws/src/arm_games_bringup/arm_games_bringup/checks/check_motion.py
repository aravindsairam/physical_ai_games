"""Reach poses, move in straight lines, and use the gripper."""
import math

from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_skills.motion import MotionClient
from arm_games_skills.poses import top_down_quat
from tf2_msgs.msg import TFMessage

from .check_fk_consistency import chain, rotate
from .common import require, run_check


def body(node):
    latest = {}
    node.create_subscription(TFMessage, "/sim_tf", lambda m: latest.update(tf=m), 10)
    board_z = BoardGeometry.from_config(load_config()).board_z
    motion = MotionClient(node)
    down = top_down_quat(0.0)

    require(motion.move_to_named("ready"), "could not reach 'ready'")
    target = (0.30, 0.0, board_z + 0.15)
    require(motion.move_to_pose(target, down), "PTP move failed")
    start, _ = motion.tcp_pose()
    error = math.dist(start, target)
    require(error < 0.002, f"PTP ended {error * 1000:.2f} mm off")

    require(motion.move_to_pose((target[0], target[1], target[2] - 0.05), down, linear=True), "LIN move failed")
    end, _ = motion.tcp_pose()
    require(abs(start[2] - end[2] - 0.05) < 0.002, f"z dropped by {start[2] - end[2]:.4f}")
    require(abs(start[0] - end[0]) < 0.002 and abs(start[1] - end[1]) < 0.002, "LIN move drifted sideways")

    _, gripper = chain(latest["tf"], "base_link", "gripper_end")
    approach = rotate(gripper, (1.0, 0.0, 0.0))         # the tool's z axis is gripper_end's x axis
    require(-approach[2] > 0.999, f"the tool is tilted in the sim: approach {approach}")

    opened = motion.set_gripper(0.10)
    require(abs(opened - 0.10) < 0.004, f"opened to {opened:.4f}")
    closed = motion.set_gripper(0.0)
    require(closed < 0.004, f"closed to {closed:.4f}")
    require(not motion.is_reachable((2.0, 0.0, 0.0), down), "2 m away was called reachable")
    require(motion.is_reachable(target, down), "a pose it just visited was called unreachable")
    require(motion.move_to_named("ready"), "could not return to 'ready'")
    return f"PTP error {error * 1000:.2f} mm, opening {opened:.4f} to {closed:.4f}"


def main():
    run_check("motion", body)
