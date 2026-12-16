"""The hand camera reaches the overview and a close view of every square without disturbing a piece."""
import math
import time

from arm_games_agent.camera_client import CameraClient
from arm_games_common.chess_layout import START_FEN
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check, save_image

# Corner to corner, so the moves between views are long ones too.
ORDER = [f + r for r in "18273645" for f in "ahbgcfde"]


def body(node):
    world, skills, camera = WorldClient(node), SkillClient(node), CameraClient(node, settle_s=1.5)
    require(skills.run("reset", new_game=True).ok, "reset failed")
    world.send("set_position", fen=START_FEN)
    time.sleep(1.0)
    before = {o["id"]: o["xyz"] for o in world.objects()}
    require(skills.run("look_at", where="board").ok, "cannot look at the board")
    save_image(camera.grab("hand", timeout_s=20.0), "hand_board.png")
    unreachable = []
    for square in ORDER:
        if not skills.run("look_at", where=square).ok:
            unreachable.append(square)
        elif square in ("e8", "d7", "a1", "e2", "h4"):
            save_image(camera.grab("hand", timeout_s=20.0), f"hand_{square}.png")
    skills.run("home")
    require(not unreachable, f"cannot look at {unreachable}")
    moved = [i for i, xyz in before.items()
             if math.dist(xyz, next(o["xyz"] for o in world.objects(max_age_s=5.0) if o["id"] == i)) > 0.002]
    require(not moved, f"looking moved {moved}")
    return "overview and 64 close views, no piece disturbed"


def main():
    run_check("hand camera", body)
