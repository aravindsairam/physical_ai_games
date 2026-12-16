"""The sim's arm and the ROS description agree on where the gripper is."""
import math
import time

from control_msgs.action import FollowJointTrajectory
from rclpy.action import ActionClient
from rclpy.time import Time
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformListener
from trajectory_msgs.msg import JointTrajectoryPoint

from .common import require, run_check, wait_for

JOINTS = [f"joint{i}" for i in range(1, 7)]
CONFIGS = [
    [0.0, 0.3, 0.6, 0.0, 0.0, 0.0],
    [0.5, 0.6, 1.0, 0.3, -0.4, 0.8],
    [-0.8, 1.2, 1.8, -0.6, 0.5, -1.0],
    [1.2, 1.6, 2.4, 1.0, -1.0, 2.0],
    [-1.5, 0.9, 0.4, -1.2, 1.2, -2.5],
]


def quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def rotate(q, v):
    x, y, z, w = q
    return quat_mul(quat_mul(q, (*v, 0.0)), (-x, -y, -z, w))[:3]


def parts(transform):
    t, r = transform.translation, transform.rotation
    return (t.x, t.y, t.z), (r.x, r.y, r.z, r.w)


def chain(message, base, tip):
    """base -> tip from the sim's transform tree."""
    by_child = {t.child_frame_id: t for t in message.transforms}
    position, rotation = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)
    frame = tip
    while frame != base:
        link = by_child[frame]
        t, q = parts(link.transform)
        moved = rotate(q, position)
        position = tuple(a + b for a, b in zip(t, moved))
        rotation = quat_mul(q, rotation)
        frame = link.header.frame_id
    return position, rotation


def angle_between(a, b):
    return 2 * math.degrees(math.acos(min(1.0, abs(sum(x * y for x, y in zip(a, b))))))


def send_trajectory(node, client, names, positions, seconds):
    goal = FollowJointTrajectory.Goal()
    goal.trajectory.joint_names = names
    point = JointTrajectoryPoint(positions=positions)
    point.time_from_start.sec = int(seconds)
    goal.trajectory.points = [point]
    sent = client.send_goal_async(goal)
    handle = wait_for(lambda: sent.done() and sent.result(), 10.0, "trajectory goal got no answer")
    require(handle.accepted, "trajectory goal rejected")
    result = handle.get_result_async()
    wait_for(result.done, seconds * 4 + 10.0, "trajectory did not finish")


def body(node):
    latest = {}
    node.create_subscription(TFMessage, "/sim_tf", lambda m: latest.update(tf=m), 10)
    buffer = Buffer()
    TransformListener(buffer, node)
    client = ActionClient(node, FollowJointTrajectory, "/arm_controller/follow_joint_trajectory")
    require(client.wait_for_server(timeout_sec=10.0),
            "action server /arm_controller/follow_joint_trajectory not available")
    worst = (0.0, 0.0)
    for config in CONFIGS:
        send_trajectory(node, client, JOINTS, config, 4)
        time.sleep(1.5)
        ros_p, ros_q = parts(buffer.lookup_transform("base_link", "gripper_end", Time()).transform)
        sim_p, sim_q = chain(latest["tf"], "base_link", "gripper_end")
        distance, angle = math.dist(ros_p, sim_p), angle_between(ros_q, sim_q)
        print(f"  {config}: ros {[round(v, 4) for v in ros_p]} sim {[round(v, 4) for v in sim_p]} "
              f"diff {distance * 1000:.2f} mm {angle:.2f} deg", flush=True)
        worst = (max(worst[0], distance), max(worst[1], angle))
    require(worst[0] < 0.002, f"position differs by {worst[0] * 1000:.2f} mm")
    require(worst[1] < 1.0, f"rotation differs by {worst[1]:.2f} deg")
    return f"worst {worst[0] * 1000:.2f} mm, {worst[1]:.2f} deg"


def main():
    run_check("fk consistency", body)
