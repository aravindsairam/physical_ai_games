"""Both arms move on their own, and the sim and ROS agree on where each one is."""
import math
import time

from control_msgs.action import FollowJointTrajectory
from rclpy.action import ActionClient
from rclpy.time import Time
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformListener

from .check_fk_consistency import CONFIGS, JOINTS, angle_between, chain, parts, send_trajectory
from .common import require, run_check, wait_for

SIDES = ("left", "right")


def body(node):
    joints, sim_tf = {}, {}
    node.create_subscription(JointState, "/joint_states", lambda m: joints.update(zip(m.name, m.position)), 10)
    for side in SIDES:
        node.create_subscription(TFMessage, f"/{side}/sim_tf", lambda m, s=side: sim_tf.update({s: m}), 10)
    buffer = Buffer()
    TransformListener(buffer, node)
    expected = {f"{s}_{j}" for s in SIDES for j in JOINTS + ["gripper_joint1", "gripper_joint2"]}
    wait_for(lambda: expected <= set(joints), 60.0, f"missing joints: {sorted(expected - set(joints))}")
    arms = {s: ActionClient(node, FollowJointTrajectory, f"/{s}_arm_controller/follow_joint_trajectory") for s in SIDES}
    for side, client in arms.items():
        require(client.wait_for_server(timeout_sec=30.0), f"no controller for the {side} arm")

    worst = (0.0, 0.0)
    for side, other in (SIDES, SIDES[::-1]):
        still = {j: joints[f"{other}_{j}"] for j in JOINTS}
        for config in CONFIGS[:3]:
            send_trajectory(node, arms[side], [f"{side}_{j}" for j in JOINTS], config, 4)
            time.sleep(1.5)
            off = max(abs(joints[f"{side}_{j}"] - v) for j, v in zip(JOINTS, config))
            require(off < 0.02, f"the {side} arm stopped {off:.3f} rad from its goal")
            ros_p, ros_q = parts(buffer.lookup_transform("world", f"{side}_gripper_end", Time()).transform)
            sim_p, sim_q = chain(sim_tf[side], "world", "gripper_end")
            distance, angle = math.dist(ros_p, sim_p), angle_between(ros_q, sim_q)
            print(f"  {side} {config}: ros {[round(v, 4) for v in ros_p]} sim {[round(v, 4) for v in sim_p]} "
                  f"diff {distance * 1000:.2f} mm {angle:.2f} deg", flush=True)
            worst = (max(worst[0], distance), max(worst[1], angle))
        moved = max(abs(joints[f"{other}_{j}"] - v) for j, v in still.items())
        require(moved < 0.005, f"the {other} arm moved {moved:.4f} rad while the {side} arm was driven")
        send_trajectory(node, arms[side], [f"{side}_{j}" for j in JOINTS], [0.0, 0.42, 1.82, -1.17, 0.0, 0.0], 4)
        time.sleep(1.5)
    require(worst[0] < 0.002, f"position differs by {worst[0] * 1000:.2f} mm")
    require(worst[1] < 1.0, f"rotation differs by {worst[1]:.2f} deg")
    return f"worst {worst[0] * 1000:.2f} mm, {worst[1]:.2f} deg"


def main():
    run_check("dual arm", body)
