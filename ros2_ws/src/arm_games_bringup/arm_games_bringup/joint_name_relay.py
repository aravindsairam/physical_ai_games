"""Both simulated arms call their joints joint1 to gripper_joint2; ROS needs them apart.

Adds the prefix on the way out of the simulator and removes it on the way in.
"""
import rclpy
from arm_games_common.two_arms import PREFIXES, prefix_names, strip_names
from rclpy.executors import ExternalShutdownException
from sensor_msgs.msg import JointState


class JointNameRelay:
    def __init__(self, node, prefix: str):
        space = "/" + prefix.rstrip("_")
        self._node, self._prefix, self._complained = node, prefix, False
        self._states = node.create_publisher(JointState, f"{space}/prefixed_joint_states", 10)
        self._commands = node.create_publisher(JointState, f"{space}/isaac_joint_commands", 10)
        node.create_subscription(JointState, f"{space}/isaac_joint_states", self._on_state, 10)
        node.create_subscription(JointState, f"{space}/prefixed_joint_commands", self._on_command, 10)

    def _on_state(self, msg: JointState) -> None:
        msg.name = prefix_names(msg.name, self._prefix)
        self._states.publish(msg)

    def _on_command(self, msg: JointState) -> None:
        try:
            msg.name = strip_names(msg.name, self._prefix)
        except ValueError as error:
            if not self._complained:
                self._complained = True
                self._node.get_logger().error(f"dropped a joint command: {error}")
            return
        self._commands.publish(msg)


def main():
    rclpy.init()
    node = rclpy.create_node("joint_name_relay")
    relays = [JointNameRelay(node, prefix) for prefix in PREFIXES]
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        del relays
        rclpy.try_shutdown()
