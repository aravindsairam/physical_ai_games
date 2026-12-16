"""The robot plays black's side of a scripted 30-move game, pointing at each piece with a small error."""
import math
import random
import time

from arm_games_agent.chess_moves import black_move_to_skill_calls, white_move_to_world_commands
from arm_games_agent.chess_referee import ACCEPTED, ChessReferee
from arm_games_agent.ground_truth import physical_board
from arm_games_agent.test_games import REPLAY_GAME_SAN
from arm_games_common.config import load_config
from arm_games_common.geometry import BoardGeometry
from arm_games_skills.motion import MotionClient
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .common import require, run_check
from .pointing import Pointer

MIN_OK_RATIO, MAX_RESETS = 0.98, 1
POINTING_ERROR_M = 0.003


def body(node):
    geom = BoardGeometry.from_config(load_config())
    world, skills, referee = WorldClient(node), SkillClient(node), ChessReferee()
    point, rng = Pointer(MotionClient(node), skills, geom), random.Random(3)

    def run(name, args):
        if name != "pick":
            return skills.run(name, **args)
        on_square = next(o for o in world.objects() if geom.square_at(*o["xyz"][:2]) == args["square"])
        return point.pick(on_square, args["piece"], error_m=POINTING_ERROR_M * math.sqrt(rng.random()),
                          direction=rng.uniform(0, 2 * math.pi))

    require(skills.run("reset", new_game=True).ok, "reset failed")
    world.send("set_position", fen=referee.board.fen())
    ok_calls = all_calls = resets = 0
    began = time.monotonic()
    for number, (white, black) in enumerate(zip(REPLAY_GAME_SAN[::2], REPLAY_GAME_SAN[1::2]), start=1):
        move = referee.board.parse_san(white)
        for name, args in white_move_to_world_commands(referee.board, move):
            world.send(name, **args)
        referee.push_white(white)

        calls = black_move_to_skill_calls(referee.board, referee.board.parse_san(black))
        results = []
        for name, args in calls:
            results.append((name, args, run(name, args)))
            if not results[-1][2].ok:
                break                               # the rest of the move makes no sense now
        all_calls += len(results)
        ok_calls += sum(r.ok for _, _, r in results)
        referee.announce(black)
        wanted = referee.expected_after_pending()
        objects = world.objects()
        found = physical_board(objects, geom)
        if all(r.ok for _, _, r in results) and referee.end_turn(found) == ACCEPTED:
            worst = max(math.dist(o["xyz"][:2], geom.square_center(geom.square_at(*o["xyz"][:2]))[:2])
                        for o in objects if geom.square_at(*o["xyz"][:2]))
            print(f"  {number}. {white} {black}: ok, {len(results)} calls, "
                  f"largest offset on the board {worst * 1000:.1f} mm", flush=True)
        else:
            resets += 1
            bad = [f"{n} {a} -> {r.message}" for n, a, r in results if not r.ok]
            print(f"  {number}. {white} {black}: RESET; {bad or 'board differs'}; missing "
                  f"{sorted(wanted.items() - found.items())}, extra {sorted(found.items() - wanted.items())}", flush=True)
            require(referee.end_turn(wanted) == ACCEPTED, "the scripted move was refused")
            skills.run("reset")
            world.send("set_position", fen=referee.board.fen())
        skills.run("home")
    minutes = (time.monotonic() - began) / 60
    summary = f"{ok_calls}/{all_calls} calls ok, {resets} resets, {minutes:.1f} minutes"
    require(ok_calls / all_calls >= MIN_OK_RATIO and resets <= MAX_RESETS, summary)
    return summary


def main():
    run_check("replay", body)
