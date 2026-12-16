"""How far off may Claude point? Picks black pieces out of the starting rows with growing error."""
import math
import random
import time

from arm_games_common.chess_layout import START_FEN
from arm_games_common.config import load_config
from arm_games_common.geometry import PIECE_LETTER, BoardGeometry
from arm_games_skills.motion import MotionClient
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check
from .pointing import Pointer

PIECES = ["p_b7", "r_a8", "k_e8", "n_g8", "p_e7", "q_d8", "b_c8", "p_h7"]
ERRORS_MM = (0, 3, 5, 7)
MUST_WORK_MM = 3
NAMES = {letter: name for name, letter in PIECE_LETTER.items()}


def body(node):
    geom = BoardGeometry.from_config(load_config())
    world, skills = WorldClient(node), SkillClient(node)
    point, rng, good = Pointer(MotionClient(node), skills, geom), random.Random(5), {}
    for error in ERRORS_MM:
        good[error] = 0
        for piece_id in PIECES:
            skills.run("reset")
            world.send("set_position", fen=START_FEN)
            time.sleep(0.8)
            before = {o["id"]: o for o in world.objects()}
            square = piece_id[2:]
            direction = rng.uniform(0, 2 * math.pi)
            picked = point.pick(before[piece_id], NAMES[piece_id[0]], error_m=error / 1000, direction=direction)
            placed = skills.run("place", square=square) if picked.ok else picked
            time.sleep(0.3)
            after = {o["id"]: o for o in world.objects()}
            hit = [i for i, o in after.items() if i != piece_id
                   and (math.dist(o["xyz"], before[i]["xyz"]) > 0.003 or o["up_z"] < 0.99)]
            off = math.dist(after[piece_id]["xyz"], geom.square_center(square)) * 1000
            ok = placed.ok and not hit and off < 12 and after[piece_id]["up_z"] > 0.98
            good[error] += ok
            print(f"  pointed {error} mm off ({math.degrees(direction):3.0f} deg), {piece_id}: {picked.message}; "
                  f"landed {off:.1f} mm off{'; hit ' + ', '.join(hit) if hit else ''}{'' if ok else '  <-- BAD'}", flush=True)
    skills.run("home")
    summary = ", ".join(f"{e} mm: {n}/{len(PIECES)}" for e, n in good.items())
    require(all(good[e] == len(PIECES) for e in ERRORS_MM if e <= MUST_WORK_MM), summary)
    return summary


def main():
    run_check("pointing", body)
