"""The four views and two rolls really show all 54 stickers, upright, with the neighbours as promised."""
from pathlib import Path

import cv2
import numpy as np
from arm_games_agent.camera_client import CameraClient
from arm_games_agent.cube_solver import faces_to_facelets
from arm_games_common.config import load_config
from arm_games_common.cube_model import SOLVED, apply_moves, scramble_moves
from arm_games_common.cube_views import VIEWS, upright
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check
from arm_games_agent.cube_picture_audit import read_face

OUT = Path("recordings/checks")


def read_cube(look, roll, size: float) -> tuple[list[dict], dict]:
    """All six faces as Claude would report them, and the middle stickers now on the left and right.

    look(where) gives a raw picture; roll(arm, direction) turns the cube over.
    """
    rows = {w: read_face(look(w), w, size) for w in VIEWS}
    seen = {w: r[1][1] for w, r in rows.items()}
    faces = [{"centre": r[1][1], "top": seen[VIEWS[w].above], "rows": r} for w, r in rows.items()]
    for arm, where in (("right", "left"), ("left", "right")):
        roll(arm, "half")                       # a hidden face comes up on the other arm's side
        hidden = read_face(look(where), where, size)
        seen[where] = hidden[1][1]
        faces.append({"centre": hidden[1][1], "top": seen[VIEWS[where].above], "rows": hidden})
    return faces, {"left": seen["left"], "right": seen["right"]}


def body(node):
    size, world, skills = load_config()["cube"]["size"], WorldClient(node), SkillClient(node)
    camera = CameraClient(node, settle_s=1.5)
    OUT.mkdir(parents=True, exist_ok=True)
    for seed in (1,):
        state = apply_moves(SOLVED, scramble_moves(20, seed))
        skills.run("reset", timeout_s=120.0)
        world.send("set_cube", facelets=state)

        def look(where):
            result = skills.run("look_at", timeout_s=120.0, where=where)
            require(result.ok, f"look_at {where}: {result.message}")
            png = camera.grab(f"{VIEWS[where].arm}_hand")
            picture = upright(where, cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR))
            cv2.imwrite(str(OUT / f"cube_{seed}_{where}.png"), picture)
            return png

        def roll(arm, direction):
            result = skills.run("roll_cube", timeout_s=300.0, arm=arm, direction=direction)
            require(result.ok, f"roll_cube {arm}: {result.message}")

        faces, _ = read_cube(look, roll, size)
        for face in faces:
            print(f"  {face['centre']:7} top {face['top']:7} {face['rows']}", flush=True)
        require(world.objects()[0]["facelets"] == state, "rolling the cube changed the puzzle")
        require(faces_to_facelets(faces) == state, "the pictures do not show the cube as it is")
    return "a scramble read from six pictures each"


def main():
    run_check("cube pictures", body)
