"""Picking up and putting back each black piece does not disturb its neighbours."""
import math
import time

from arm_games_common.chess_layout import START_FEN
from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_skills.chess_skills import OPEN_MARGIN, RELEASE_GAP
from arm_games_skills.motion import MotionClient
from arm_games_skills.pick_place import pick_at, place_at
from arm_games_skills.workcell import add_chess_workcell
from arm_games_skills.world_client import WorldClient

from .common import require, run_check


def body(node):
    cfg = load_config()
    geom, yaw = BoardGeometry.from_config(cfg), math.radians(cfg["motion"]["grasp_yaw_deg"])
    safe_z = geom.board_z + cfg["motion"]["safe_height"]
    world, motion = WorldClient(node), MotionClient(node)
    add_chess_workcell(node, cfg)
    require(motion.move_to_named("ready"), "could not reach 'ready'")
    world.send("set_position", fen=START_FEN)
    time.sleep(2.0)
    disturbed, failed, worst_own = [], [], 0.0
    for piece_id in [f"{k}_{f}8" for f, k in zip("abcdefgh", "rnbqkbnr")] + [f"p_{f}7" for f in "abcdefgh"]:
        kind, square = piece_id.split("_")
        before = {o["id"]: o for o in world.objects()}
        x, y, z = geom.square_center(square)
        opening, grip = geom.grip_width(kind) + OPEN_MARGIN, z + geom.grip_height(kind)
        picked = pick_at(motion, (x, y, grip), open_to=opening, safe_z=safe_z, yaw=yaw)
        placed = place_at(motion, (x, y, grip + RELEASE_GAP), open_to=opening, safe_z=safe_z, yaw=yaw)
        time.sleep(0.3)
        after = {o["id"]: o for o in world.objects()}
        if not (picked.ok and placed.ok):
            failed.append(f"{piece_id} ({picked.message}, {placed.message})")
        hit = [i for i, o in after.items() if i != piece_id and
               (math.dist(o["xyz"], before[i]["xyz"]) > 0.002 or before[i]["up_z"] - o["up_z"] > 0.01)]
        disturbed += [f"{piece_id} hit {i}" for i in hit]
        own = math.dist(after[piece_id]["xyz"], (x, y, z))
        worst_own = max(worst_own, own)
        print(f"  {piece_id}: {picked.message}, {placed.message}, {own * 1000:.1f} mm off "
              f"(dx {(after[piece_id]['xyz'][0] - x) * 1000:.1f}, dy {(after[piece_id]['xyz'][1] - y) * 1000:.1f}), "
              f"up {after[piece_id]['up_z']:.3f}, neighbours hit: {hit or 'none'}", flush=True)
    motion.move_to_named("ready")
    world.send("set_position", fen=START_FEN)
    require(not failed, "failed: " + ", ".join(failed))
    require(not disturbed, "; ".join(disturbed))
    return f"16 pieces, own offset at most {worst_own * 1000:.1f} mm"


def main():
    run_check("clearance", body)
