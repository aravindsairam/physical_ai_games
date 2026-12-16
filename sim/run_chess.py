"""The chess scene: arm, board, pieces, cameras and world commands."""
import argparse

from arm_games_sim.app import add_clock, run_loop, set_view, setup_physics, start_app

parser = argparse.ArgumentParser()
parser.add_argument("--headless", action="store_true")
args, _ = parser.parse_known_args()
app = start_app(args.headless)

from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_common.hand_camera import CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, FIELD_OF_VIEW_DEG, RESOLUTION
from arm_games_sim.arm import add_arm, add_hand_camera_mount, add_joint_bridge
from arm_games_sim.cameras import LIVE_HZ, LIVE_RESOLUTION, add_camera, focal_length
from arm_games_sim.chess_scene import ChessScene
from arm_games_sim.world_bridge import WorldBridge

cfg = load_config()
geom = BoardGeometry.from_config(cfg)
add_arm("/World/arm", cfg)
scene = ChessScene(cfg, geom)
scene.build()
setup_physics(cfg["sim"]["physics_hz"])
add_clock()
add_joint_bridge("/World/arm")

# Claude's only camera rides on the hand. The viewers' gripper view is the same camera, cut wider.
hand = add_hand_camera_mount("/World/arm")
add_camera("hand", CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, focal_length(FIELD_OF_VIEW_DEG),
           resolution=(RESOLUTION, RESOLUTION), parent=hand)
add_camera("wrist", CAMERA_EYE, CAMERA_TARGET, CAMERA_UP, focal_length(80), resolution=LIVE_RESOLUTION,
           rate_hz=LIVE_HZ, parent=hand)

# For people watching, never for Claude.
SCENE = dict(eye=(1.30, -0.88, 0.62), target=(0.12, 0.0, 0.17))
add_camera("scene", up=(0, 0, 1), focal_length_mm=19, resolution=LIVE_RESOLUTION, rate_hz=LIVE_HZ, **SCENE)
set_view(**SCENE)

bridge = WorldBridge()
scene.register(bridge)


def on_frame(sim_time: float) -> None:
    scene.update(sim_time)
    bridge.spin_once(sim_time, scene.objects)


run_loop(app, on_frame)
