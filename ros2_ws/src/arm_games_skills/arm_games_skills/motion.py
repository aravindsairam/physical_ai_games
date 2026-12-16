"""Blocking motion calls for one arm, on top of MoveIt and the gripper controller.

The node that owns a MotionClient must be spinning in a background executor.
"""
import threading
import time

from control_msgs.action import FollowJointTrajectory
from geometry_msgs.msg import Pose, PoseStamped
from moveit_msgs.action import MoveGroup
from moveit_msgs.msg import (Constraints, JointConstraint, MoveItErrorCodes, OrientationConstraint,
                             PositionConstraint)
from moveit_msgs.srv import GetPositionIK
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.duration import Duration
from rclpy.time import Time
from sensor_msgs.msg import JointState
from shape_msgs.msg import SolidPrimitive
from tf2_ros import Buffer, TransformListener
from trajectory_msgs.msg import JointTrajectoryPoint

from .settle import StillnessDetector

PILZ = "pilz_industrial_motion_planner"
# The named states of the SRDF that skills use, as joint values in group order.
NAMED_STATES = {
    "home": (0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    # Tucked over the base: out of the top camera's view, and no higher than it has to be.
    "ready": (0.0, 0.42, 1.82, -1.17, 0.0, 0.0),
}
ARM_JOINTS = tuple(f"joint{i}" for i in range(1, 7))
ROLL_LIMIT = 3.14               # of the last joint, either way
ROLL_SIGN = -1                  # the last joint's axis points back into the arm, against the tool
MAX_FINGER_OPENING = 0.05
GRIPPER_SPEED = 0.08            # metres per second for each finger
CALL_TIMEOUT_S = 10.0
MOTION_TIMEOUT_S = 90.0


def _wait(future, timeout_s: float):
    """Block until the future is done; None on timeout. Needs another thread to spin."""
    done = threading.Event()
    future.add_done_callback(lambda _: done.set())
    return future.result() if done.wait(timeout_s) else None


class MotionClient:
    def __init__(self, node, *, group: str = "arm", tip_link: str = "gripper_tcp",
                 base_frame: str = "base_link",
                 gripper_action: str = "/gripper_controller/follow_joint_trajectory",
                 gripper_joints: tuple[str, str] = ("gripper_joint1", "gripper_joint2"),
                 joint_states_topic: str = "/joint_states"):
        self._node = node
        self._group = group
        self._tip = tip_link
        self._base = base_frame
        self._gripper_joints = tuple(gripper_joints)
        prefix = tip_link[: -len("gripper_tcp")] if tip_link.endswith("gripper_tcp") else ""
        self._arm_joints = tuple(prefix + j for j in ARM_JOINTS)
        callbacks = ReentrantCallbackGroup()
        self._move = ActionClient(node, MoveGroup, "/move_action", callback_group=callbacks)
        self._grip = ActionClient(node, FollowJointTrajectory, gripper_action, callback_group=callbacks)
        self._ik = node.create_client(GetPositionIK, "/compute_ik", callback_group=callbacks)
        self._tf = Buffer()
        self._tf_listener = TransformListener(self._tf, node)
        self._joints = {}
        node.create_subscription(JointState, joint_states_topic, self._on_joints, 10, callback_group=callbacks)

    # --- arm ---------------------------------------------------------------

    def move_to_pose(self, xyz, quat_xyzw, *, linear: bool = False, speed: float = 0.5) -> bool:
        pose = self._pose(xyz, quat_xyzw)
        region = SolidPrimitive(type=SolidPrimitive.SPHERE, dimensions=[0.0005])
        position = PositionConstraint(link_name=self._tip, weight=1.0)
        position.header.frame_id = self._base
        position.constraint_region.primitives = [region]
        position.constraint_region.primitive_poses = [Pose(position=pose.position)]
        position.constraint_region.primitive_poses[0].orientation.w = 1.0
        orientation = OrientationConstraint(link_name=self._tip, orientation=pose.orientation, weight=1.0,
                                            absolute_x_axis_tolerance=0.002, absolute_y_axis_tolerance=0.002,
                                            absolute_z_axis_tolerance=0.002)
        orientation.header.frame_id = self._base
        goal = Constraints(position_constraints=[position], orientation_constraints=[orientation])
        return self._plan_and_run(goal, "LIN" if linear else "PTP", speed)

    def move_to_named(self, name: str, *, speed: float = 0.5) -> bool:
        return self._move_joints(NAMED_STATES[name], speed)

    def roll_tool(self, delta_rad: float, *, speed: float = 0.5) -> bool:
        """Turn the tool about its own pointing direction (right-hand rule) with the last joint alone.
        False, without moving, if that joint cannot turn so far."""
        room_neg, room_pos = self.roll_room()
        if not -room_neg <= delta_rad <= room_pos:
            return False
        *others, last = (self._position(j) for j in self._arm_joints)
        return self._move_joints([*others, last + ROLL_SIGN * delta_rad], speed)

    def roll_room(self) -> tuple[float, float]:
        """How far the tool can still roll in the negative and the positive direction."""
        last = ROLL_SIGN * self._position(self._arm_joints[-1])
        return max(0.0, ROLL_LIMIT + last), max(0.0, ROLL_LIMIT - last)

    def is_reachable(self, xyz, quat_xyzw) -> bool:
        if not self._ik.wait_for_service(timeout_sec=CALL_TIMEOUT_S):
            raise RuntimeError("/compute_ik is not available")
        request = GetPositionIK.Request()
        request.ik_request.group_name = self._group
        request.ik_request.ik_link_name = self._tip
        request.ik_request.avoid_collisions = True
        request.ik_request.timeout = Duration(seconds=0.2).to_msg()
        request.ik_request.pose_stamped = PoseStamped(pose=self._pose(xyz, quat_xyzw))
        request.ik_request.pose_stamped.header.frame_id = self._base
        request.ik_request.robot_state.is_diff = True
        response = _wait(self._ik.call_async(request), CALL_TIMEOUT_S)
        return response is not None and response.error_code.val == MoveItErrorCodes.SUCCESS

    def tcp_pose(self) -> tuple[tuple[float, float, float], tuple[float, float, float, float]]:
        t = self._tf.lookup_transform(self._base, self._tip, Time(), timeout=Duration(seconds=2.0)).transform
        p, q = t.translation, t.rotation
        return (p.x, p.y, p.z), (q.x, q.y, q.z, q.w)

    def _move_joints(self, positions, speed: float) -> bool:
        goal = Constraints(joint_constraints=[
            JointConstraint(joint_name=j, position=float(v), tolerance_above=0.001, tolerance_below=0.001, weight=1.0)
            for j, v in zip(self._arm_joints, positions)])
        return self._plan_and_run(goal, "PTP", speed)

    # --- gripper -----------------------------------------------------------

    def set_gripper(self, opening_m: float) -> float:
        """Drive both fingers; returns the measured opening once they stop."""
        target = min(max(opening_m / 2, 0.0), MAX_FINGER_OPENING)
        travel = max((abs(self._position(j) - target) for j in self._gripper_joints), default=0.0)
        seconds = max(0.3, travel / GRIPPER_SPEED)
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = list(self._gripper_joints)
        goal.trajectory.points = [JointTrajectoryPoint(
            positions=[target, target], time_from_start=Duration(seconds=seconds).to_msg())]
        if not self._grip.wait_for_server(timeout_sec=CALL_TIMEOUT_S):
            raise RuntimeError("the gripper controller is not available")
        handle = _wait(self._grip.send_goal_async(goal), CALL_TIMEOUT_S)
        if handle is None or not handle.accepted:
            raise RuntimeError("the gripper controller refused the goal")
        _wait(handle.get_result_async(), seconds * 4 + 3.0)
        self._wait_until_still(self._gripper_joints, tolerance=0.0003, hold_s=0.3, timeout_s=3.0)
        return self.gripper_opening()

    def gripper_opening(self) -> float:
        return sum(self._position(j) for j in self._gripper_joints)

    # --- internals ---------------------------------------------------------

    def _on_joints(self, msg: JointState) -> None:
        self._joints = dict(zip(msg.name, msg.position))

    def _position(self, joint: str) -> float:
        deadline = time.monotonic() + CALL_TIMEOUT_S
        while joint not in self._joints:
            if time.monotonic() > deadline:
                raise RuntimeError(f"no joint state for {joint}")
            time.sleep(0.02)
        return self._joints[joint]

    def _now(self) -> float:
        return self._node.get_clock().now().nanoseconds * 1e-9

    def _wait_until_still(self, joints, *, tolerance: float, hold_s: float, timeout_s: float) -> None:
        """Wait (in node time) until every joint stays within tolerance for hold_s."""
        detector = StillnessDetector(tolerance, hold_s)
        start = self._now()
        give_up = time.monotonic() + timeout_s * 5
        while self._now() - start < timeout_s and time.monotonic() < give_up:
            if detector.update(self._now(), [self._position(j) for j in joints]):
                return
            time.sleep(0.01)

    @staticmethod
    def _pose(xyz, quat_xyzw) -> Pose:
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = (float(v) for v in xyz)
        (pose.orientation.x, pose.orientation.y, pose.orientation.z,
         pose.orientation.w) = (float(v) for v in quat_xyzw)
        return pose

    def _plan_and_run(self, constraints: Constraints, planner: str, speed: float) -> bool:
        if not self._move.wait_for_server(timeout_sec=CALL_TIMEOUT_S):
            raise RuntimeError("move_group is not available")
        goal = MoveGroup.Goal()
        goal.request.group_name = self._group
        goal.request.pipeline_id = PILZ
        goal.request.planner_id = planner
        goal.request.num_planning_attempts = 1
        goal.request.allowed_planning_time = 5.0
        goal.request.max_velocity_scaling_factor = float(speed)
        goal.request.max_acceleration_scaling_factor = float(speed)
        goal.request.start_state.is_diff = True
        goal.request.goal_constraints = [constraints]
        goal.planning_options.planning_scene_diff.is_diff = True
        goal.planning_options.planning_scene_diff.robot_state.is_diff = True
        handle = _wait(self._move.send_goal_async(goal), CALL_TIMEOUT_S)
        if handle is None or not handle.accepted:
            return False
        wrapped = _wait(handle.get_result_async(), MOTION_TIMEOUT_S)
        if wrapped is None:
            _wait(handle.cancel_goal_async(), CALL_TIMEOUT_S)
            return False
        self._wait_until_still(self._arm_joints, tolerance=0.001, hold_s=0.1, timeout_s=2.0)
        code = wrapped.result.error_code.val
        if code != MoveItErrorCodes.SUCCESS:
            self._node.get_logger().warning(f"{planner} motion failed with MoveIt error code {code}")
        return code == MoveItErrorCodes.SUCCESS
