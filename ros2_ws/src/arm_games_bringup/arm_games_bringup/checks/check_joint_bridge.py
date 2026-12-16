"""The sim publishes the arm's joints and follows joint commands."""
import time

from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from tf2_msgs.msg import TFMessage

from .common import require, run_check, wait_for

JOINTS = {f"joint{i}" for i in range(1, 7)} | {"gripper_joint1", "gripper_joint2"}


def body(node):
    latest = {}
    node.create_subscription(JointState, "/isaac_joint_states", lambda m: latest.update(joints=m), 10)
    node.create_subscription(Clock, "/clock", lambda m: latest.update(clock=m), 10)
    node.create_subscription(TFMessage, "/sim_tf", lambda m: latest.update(tf=m), 10)
    commands = node.create_publisher(JointState, "/isaac_joint_commands", 10)

    msg = wait_for(lambda: latest.get("joints"), 60.0, "no /isaac_joint_states within 60 s")
    require(set(msg.name) == JOINTS, f"unexpected joint names {sorted(msg.name)}")

    def drive(target):
        end = time.monotonic() + 4.0
        while time.monotonic() < end:
            commands.publish(JointState(name=["joint1"], position=[target]))
            time.sleep(0.05)
        joints = latest["joints"]
        actual = joints.position[list(joints.name).index("joint1")]
        require(abs(actual - target) < 0.02, f"joint1 is {actual:.4f}, wanted {target}")
        return actual

    reached = drive(0.3)
    drive(0.0)
    require("clock" in latest, "no /clock")
    require("tf" in latest and latest["tf"].transforms, "no /sim_tf")
    return f"joint1 reached {reached:.4f}"


def main():
    run_check("joint bridge", body)
