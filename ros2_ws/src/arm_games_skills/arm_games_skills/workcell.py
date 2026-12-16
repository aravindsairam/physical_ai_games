"""Fixed furniture in the MoveIt planning scene, so motions are checked against it."""
import math

from arm_games_common.geometry import BoardGeometry
from geometry_msgs.msg import Pose
from moveit_msgs.msg import AttachedCollisionObject, CollisionObject, PlanningScene
from moveit_msgs.srv import ApplyPlanningScene
from shape_msgs.msg import SolidPrimitive

from .motion import CALL_TIMEOUT_S, _wait

MARGIN = 0.002                  # keep the boxes just below the real surfaces, where pieces are gripped


def box(name: str, size, centre, frame: str, pitch: float = 0.0) -> CollisionObject:
    """pitch turns the box about +y, in radians."""
    pose = Pose()
    pose.position.x, pose.position.y, pose.position.z = map(float, centre)
    pose.orientation.y, pose.orientation.w = math.sin(pitch / 2), math.cos(pitch / 2)
    shape = SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[float(s) for s in size])
    thing = CollisionObject(id=name, operation=CollisionObject.ADD, primitives=[shape], primitive_poses=[pose])
    thing.header.frame_id = frame
    return thing


def apply_boxes(node, boxes: list[CollisionObject], on_robot: list[AttachedCollisionObject] = ()) -> None:
    client = node.create_client(ApplyPlanningScene, "/apply_planning_scene")
    if not client.wait_for_service(timeout_sec=60.0):       # move_group may still be starting
        raise RuntimeError("/apply_planning_scene is not available")
    scene = PlanningScene(is_diff=True)
    scene.robot_state.is_diff = True
    scene.world.collision_objects = boxes
    scene.robot_state.attached_collision_objects = list(on_robot)
    response = _wait(client.call_async(ApplyPlanningScene.Request(scene=scene)), CALL_TIMEOUT_S)
    if response is None or not response.success:
        raise RuntimeError("MoveIt did not accept the workcell")


def add_chess_workcell(node, cfg: dict) -> None:
    """Table, board and the two side shelves, in the arm's base frame."""
    g = BoardGeometry.from_config(cfg)
    thickness, half = cfg["board"]["thickness"], 4 * g.square + cfg["board"]["border"]
    table_z, level = -cfg["sim"]["riser_height"] - MARGIN, g.board_z - MARGIN - thickness / 2
    rows = math.ceil(16 / g.tray_cols)
    tray_size = (g.tray_cols * g.tray_pitch, rows * g.tray_pitch, thickness)
    tray_centre = (g.tray_origin[0] + (g.tray_cols - 1) / 2 * g.tray_pitch,
                   g.tray_origin[1] - (rows - 1) / 2 * g.tray_pitch, level)
    apply_boxes(node, [
        box("table", (1.2, 1.2, 0.04), (0.25, 0.0, table_z - 0.02), "base_link"),
        box("board", (2 * half, 2 * half, thickness), (g.near_edge_x + 4 * g.square, 0.0, level), "base_link"),
        box("tray", tray_size, tray_centre, "base_link"),
        box("taken", (0.44, 0.11, thickness), (0.26, 0.275, level), "base_link"),
    ])
