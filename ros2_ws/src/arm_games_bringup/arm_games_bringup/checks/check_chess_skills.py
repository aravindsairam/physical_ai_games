"""One chess move through the skill server, exactly as Claude will run it."""
import math
import time

from arm_games_common.chess_layout import START_FEN
from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_skills.motion import MotionClient
from arm_games_skills.pick_place import RELEASED, SkillResult
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check
from .pointing import Pointer


def body(node):
    geom = BoardGeometry.from_config(load_config())
    world, skills = WorldClient(node), SkillClient(node)

    def expect(result, wanted):
        require(result == wanted, f"got {result}, wanted {wanted}")

    require(skills.run("reset", new_game=True).ok, "reset failed")
    world.send("set_position", fen=START_FEN)
    time.sleep(1.0)
    point = Pointer(MotionClient(node), skills, geom)
    pawn = lambda: next(o for o in world.objects() if o["id"] == "p_e7")
    expect(skills.run("pick", column=512, row=512, piece="pawn"), SkillResult(False, "look first, there is no picture to point in"))
    expect(point.pick(pawn(), "pawn"), SkillResult(True, "holding something, from e7"))
    expect(skills.run("pick", column=512, row=512, piece="pawn"), SkillResult(False, "already holding something"))
    expect(skills.run("place", square="e5"), SkillResult(True, RELEASED))
    empty = {"xyz": geom.square_center("e4")}
    expect(point.pick(empty, "pawn"), SkillResult(False, "nothing in the gripper, reached down on e4"))
    expect(skills.run("fly"), SkillResult(False, "unknown skill"))
    expect(skills.run("home"), SkillResult(True, "home"))
    error = math.dist(pawn()["xyz"], geom.square_center("e5"))
    require(error < 0.008 and pawn()["up_z"] > 0.99, f"the pawn is {error * 1000:.1f} mm off")
    return f"pawn {error * 1000:.1f} mm from the centre of e5"


def main():
    run_check("chess skills", body)
