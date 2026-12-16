"""The two arms of the cube stage, and what they must not bump into."""
from arm_games_common.cradle import AXIS, cradle_boxes
from arm_games_common.hand_camera import CAMERA_BODY, CAMERA_BODY_CENTRE, CAMERA_PITCH
from moveit_msgs.msg import AttachedCollisionObject

from .motion import MotionClient
from .workcell import MARGIN, apply_boxes, box


def make_cube_arms(node) -> dict[str, MotionClient]:
    return {side: MotionClient(
        node, group=f"{side}_arm", tip_link=f"{side}_gripper_tcp", base_frame="world",
        gripper_action=f"/{side}_gripper_controller/follow_joint_trajectory",
        gripper_joints=(f"{side}_gripper_joint1", f"{side}_gripper_joint2")) for side in AXIS}


def add_cube_workcell(node, cfg: dict) -> None:
    """Table and cradle, and the camera on each hand, so the arms also keep clear of those."""
    cube = cfg["cube"]
    boxes = [box("table", (1.6, 1.0, 0.04), (0, 0, -cube["cradle_height"] - MARGIN - 0.02), "world")]
    boxes += [box(f"cradle_{n}", size, centre, "world", pitch)
              for n, (size, centre, pitch) in enumerate(cradle_boxes(cube["size"], cube["cradle_height"]))]
    cameras = []
    for side in AXIS:
        hand = f"{side}_gripper_end"
        cameras.append(AttachedCollisionObject(
            link_name=hand, touch_links=[hand],
            object=box(f"{side}_camera", CAMERA_BODY, CAMERA_BODY_CENTRE, hand, CAMERA_PITCH)))
    apply_boxes(node, boxes, cameras)
