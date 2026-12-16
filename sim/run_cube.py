"""The cube scene: two arms, the cradle and the cube between them."""
import argparse

from arm_games_sim.app import add_clock, run_loop, set_view, setup_physics, start_app

parser = argparse.ArgumentParser()
parser.add_argument("--headless", action="store_true")
args, _ = parser.parse_known_args()
app = start_app(args.headless)

from arm_games_common.config import load_config
from arm_games_common.hand_camera import CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, FIELD_OF_VIEW_DEG, RESOLUTION
from arm_games_sim.arm import add_arm, add_hand_camera_mount, add_joint_bridge
from arm_games_sim.cameras import LIVE_HZ, LIVE_RESOLUTION, add_camera, focal_length
from arm_games_sim.cube_scene import CubeScene
from arm_games_sim.world_bridge import WorldBridge

cfg = load_config()
cube = cfg["cube"]
x, z = cube["arm_base_x"], -cube["cradle_height"]
add_arm("/World/left_arm", cfg, base_xyz=(-x, 0, z))
add_arm("/World/right_arm", cfg, base_xyz=(x, 0, z), base_yaw_deg=180)
scene = CubeScene(cfg)
scene.build(["/World/left_arm", "/World/right_arm"])
setup_physics(cfg["sim"]["physics_hz"])
add_clock()
add_joint_bridge("/World/left_arm", "/left")
add_joint_bridge("/World/right_arm", "/right")

# Claude's only cameras ride on the hands.
for side in ("left", "right"):
    hand = add_hand_camera_mount(f"/World/{side}_arm")
    add_camera(f"{side}_hand", CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, focal_length(FIELD_OF_VIEW_DEG),
               resolution=(RESOLUTION, RESOLUTION), parent=hand)
    add_camera(f"{side}_live", CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, focal_length(62), resolution=(640, 360),
               rate_hz=10, parent=hand)

# For people watching, never for Claude.
SCENE = dict(eye=(0.25, -1.00, 0.42), target=(0.0, 0.0, 0.07))
add_camera("scene", up=(0, 0, 1), focal_length_mm=22, resolution=LIVE_RESOLUTION, rate_hz=LIVE_HZ, **SCENE)
set_view(**SCENE)

bridge = WorldBridge()
scene.register(bridge)


def on_frame(sim_time: float) -> None:
    scene.update(sim_time)
    bridge.spin_once(sim_time, scene.objects)


run_loop(app, on_frame)
