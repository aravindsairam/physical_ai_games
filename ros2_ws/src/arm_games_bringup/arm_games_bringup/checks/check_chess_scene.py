"""Pieces stand where a FEN says, white's moves glide, and the cameras see the board."""
import math
import time

import chess
from arm_games_agent.camera_client import CameraClient
from arm_games_agent.chess_moves import white_move_to_world_commands
from arm_games_agent.picture_audit import wrong_squares
from arm_games_agent.test_games import REPLAY_GAME_SAN
from arm_games_common.chess_layout import START_FEN, fen_to_squares, initial_inventory, plan_placement
from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_common.hand_camera import overview
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient, WorldError

from .common import expect_error, require, run_check, save_image


def body(node):
    cfg = load_config()
    geom = BoardGeometry.from_config(cfg)
    world, camera = WorldClient(node), CameraClient(node, settle_s=1.5)
    pieces = lambda: {o["id"]: o for o in world.objects(max_age_s=5.0)}
    off = lambda piece, square: math.dist(piece["xyz"], geom.square_center(square))
    skills = SkillClient(node)
    require(skills.run("reset", new_game=True).ok and skills.run("look_at", where="board").ok, "cannot look at the board")

    world.send("set_position", fen=START_FEN)
    time.sleep(1.5)                             # let the pieces settle
    placed, _ = plan_placement(START_FEN, initial_inventory())
    now = pieces()
    worst = max((off(now[i], s), i) for i, s in placed.items())
    tilt = min((now[i]["up_z"], i) for i in placed)
    require(worst[0] < 0.002, f"{worst[1]} is {worst[0] * 1000:.1f} mm off")
    require(tilt[0] > 0.999, f"{tilt[1]} leans (up_z {tilt[0]})")

    # The picture must follow every kind of move: glides, and teleports of pieces at rest or just moved.
    def picture_shows(fen: str, after: str) -> None:
        wrong = wrong_squares(save_image(camera.grab("hand", timeout_s=20.0), "chess_moved.png"),
                              fen_to_squares(fen), geom, overview(geom))
        require(not wrong, f"after {after} the picture is wrong at {wrong}")

    picture_shows(START_FEN, "the start")
    game = chess.Board()
    for white, black in zip(REPLAY_GAME_SAN[:6:2], REPLAY_GAME_SAN[1:6:2]):
        move = game.parse_san(white)
        for name, args in white_move_to_world_commands(game, move):
            world.send(name, **args)
        game.push(move)
        picture_shows(game.fen(), f"gliding {white}")
        game.push_san(black)
        world.send("set_position", fen=game.fen())
        picture_shows(game.fen(), f"set_position with {black}")
    for fen in ("4k3/8/2p5/8/3P4/8/8/4K3 w - - 0 1", START_FEN):
        time.sleep(3.0)
        world.send("set_position", fen=fen)
        picture_shows(fen, "set_position at rest")

    world.send("glide", **{"from": "e2", "to": "e4"})
    require(off(pieces()["P_e2"], "e4") < cfg["sim"]["human_offset_m"] + 0.001, "e2-e4 did not arrive")
    world.send("capture_glide", square="e7")
    x, y, _ = pieces()["p_e7"]["xyz"]
    require(geom.square_at(x, y) is None, "the captured pawn is still on the board")
    expect_error(WorldError, lambda: world.send("replace", square="a2", piece="N"), "underpromotion")
    expect_error(WorldError, lambda: world.send("glide", **{"from": "e5", "to": "e6"}), "gliding from an empty square")
    world.send("set_position", fen=START_FEN)
    return f"worst offset {worst[0] * 1000:.2f} mm, least upright {tilt[0]:.5f}"


def main():
    run_check("chess scene", body)
