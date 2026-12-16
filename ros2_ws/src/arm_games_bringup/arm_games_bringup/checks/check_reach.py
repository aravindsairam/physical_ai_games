"""The arm can point straight down at every square, tray slot and the spare queen."""
import math

from arm_games_common.config import load_config
from arm_games_common.geometry import FILES, BoardGeometry
from arm_games_skills.motion import MotionClient
from arm_games_skills.poses import top_down_quat
from arm_games_skills.workcell import add_chess_workcell

from .common import require, run_check


def body(node):
    cfg = load_config()
    geom, safe = BoardGeometry.from_config(cfg), cfg["motion"]["safe_height"]
    quat = top_down_quat(math.radians(cfg["motion"]["grasp_yaw_deg"]))
    motion = MotionClient(node)
    add_chess_workcell(node, cfg)
    heights = {"low": geom.board_z + geom.grip_height("p"), "safe": geom.board_z + safe}

    def problems(spot):
        return [name for name, z in heights.items() if not motion.is_reachable((spot[0], spot[1], z), quat)]

    failures = []
    print("    " + " ".join(FILES))
    for rank in range(8, 0, -1):
        marks = []
        for file in FILES:
            bad = problems(geom.square_center(f"{file}{rank}"))
            failures += [f"{file}{rank} {b}" for b in bad]
            marks.append("x" if bad else ".")
        print(f"  {rank} " + " ".join(marks), flush=True)
    for name, spot in [(f"tray {i}", geom.tray_slot(i)) for i in range(16)] + [("spare queen", geom.spare_queen)]:
        failures += [f"{name} {b}" for b in problems(spot)]
    require(not failures, f"{len(failures)} unreachable: {', '.join(failures)}")
    for square in ("a1", "h1", "a8", "h8"):
        x, y, z = geom.square_center(square)
        require(motion.move_to_named("ready"), "could not reach 'ready'")
        require(motion.move_to_pose((x, y, z + safe), quat), f"no motion from 'ready' to above {square}")
        require(motion.move_to_pose((x, y, z + geom.grip_height("p")), quat, linear=True), f"cannot descend on {square}")
        require(motion.move_to_pose((x, y, z + safe), quat, linear=True), f"cannot rise from {square}")
    motion.move_to_named("ready")
    return f"64 squares, 16 tray slots, spare queen; square {geom.square * 1000:.0f} mm"


def main():
    run_check("reach", body)
