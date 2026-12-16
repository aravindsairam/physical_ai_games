"""Can Claude tell, with only the camera on the robot's hand, which move white made?

Thirty positions from the scripted game. Claude points the hand itself, so this runs live:
start the simulator and the launch file first.

    ros2 run arm_games_agent eval_perception pictures     free: is every overview a true picture?
    ros2 run arm_games_agent eval_perception run          PAID
"""
import argparse
import json
import sys
import time

import chess
import rclpy
from arm_games_common.chess_layout import fen_to_squares

from .chess_moves import AmbiguousMove, parse_move, white_move_to_world_commands
from .chess_prompt import SYSTEM_PROMPT, build_turn_message
from .chess_referee import AMBIGUOUS, ChessReferee
from .chess_tools import build_chess_tools
from .claude_loop import ClaudeLoop, ToolOutput
from .events import EventLog
from .spend import SpendTracker
from .test_games import REPLAY_GAME_SAN

NEEDED = 0.9
CAP_USD = 5.0


def score(results: list[dict]) -> tuple[int, int]:
    return sum(r["right"] for r in results), len(results)


def cases() -> list[dict]:
    """Each of white's moves: the position before it, the score sheet until then, and the answer."""
    referee, found = ChessReferee(), []
    for white, black in zip(REPLAY_GAME_SAN[::2], REPLAY_GAME_SAN[1::2]):
        found.append({"move_number": referee.board.fullmove_number, "score_sheet": referee.score_sheet(),
                      "fen": referee.board.fen(), "answer": white})
        referee.push_white(white)
        referee.announce(black)
        referee.end_turn(referee.expected_after_pending())
    return found


class _Listener:
    """Passes looks on to the hand and takes the first clear report as final, as the arbiter would."""

    def __init__(self, case: dict, hand):
        self._case, self._hand = case, hand
        self.said = self.ambiguous = None
        self.looks = []

    def look(self, where: str) -> ToolOutput:
        self.looks.append(where)
        return self._hand.look(where)

    def report_opponent_move(self, move: str) -> ToolOutput:
        try:
            parse_move(chess.Board(self._case["fen"]), move)
        except AmbiguousMove:
            self.ambiguous = self.ambiguous or move
            return ToolOutput(AMBIGUOUS)
        except ValueError:
            pass
        self.said = move
        return ToolOutput("thank you", ends_turn=True)


def run_case(client, claude: dict, case: dict, hand, events: EventLog, spend: SpendTracker) -> dict:
    listener = _Listener(case, hand)
    tools = [t for t in build_chess_tools(listener) if t.name in ("look", "report_opponent_move")]
    loop = ClaudeLoop(client, model=claude["model"], effort=claude["effort"], max_tokens=claude["max_tokens"],
                      system=SYSTEM_PROMPT, tools=tools, max_tool_calls=12, events=events, spend=spend)
    outcome = loop.run_turn(build_turn_message(move_number=case["move_number"], score_sheet=case["score_sheet"],
                                               notes=[]))
    board = chess.Board(case["fen"])
    try:
        right = listener.said is not None and parse_move(board, listener.said) == board.parse_san(case["answer"])
    except ValueError:
        right = False
    return {"move_number": case["move_number"], "answer": case["answer"], "said": listener.said, "right": right,
            "ambiguous_first": listener.ambiguous, "looks": listener.looks, "status": outcome.status,
            "detail": outcome.detail}


class _Workcell:
    """The real robot, set up with one position after another."""

    def __init__(self, events):
        from arm_games_common.config import load_config
        from arm_games_common.geometry import BoardGeometry
        from arm_games_skills.skill_client import SkillClient
        from arm_games_skills.world_client import WorldClient

        from .camera_client import CameraClient
        from .chess_backend import RealChessBackend
        from .console import Interrupt
        from .runtime import start_node

        node = start_node("eval_perception")
        self._geom = BoardGeometry.from_config(load_config())
        self._world, self._skills = WorldClient(node), SkillClient(node)
        self.hand = RealChessBackend(referee=ChessReferee(), skills=self._skills, world=self._world, geom=self._geom,
                                     camera=CameraClient(node, settle_s=1.5), events=events, interrupt=Interrupt())
        if not self._skills.run("reset", new_game=True).ok:
            sys.exit("The robot is not ready. Is the launch file running?")

    def set_up(self, case: dict) -> None:
        """Show the position after white's move, and stop if the hand's overview does not show it."""
        import cv2
        import numpy as np
        from arm_games_common.hand_camera import overview

        from .picture_audit import wrong_squares

        board = chess.Board(case["fen"])
        self._skills.run("home")
        self._world.send("set_position", fen=case["fen"])
        move = board.parse_san(case["answer"])
        for name, args in white_move_to_world_commands(board, move):
            self._world.send(name, **args)
        board.push(move)
        for _ in range(3):
            png = self.hand.look("board").images_png[0]
            wrong = wrong_squares(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR),
                                  fen_to_squares(board.fen()), self._geom, overview(self._geom))
            if not wrong:
                return self._skills.run("home")
            time.sleep(1.0)
        sys.exit(f"The overview does not show move {case['move_number']}: wrong at {wrong}")


def main():
    from arm_games_common.config import load_config, repo_root

    from .runtime import claude_client, run_folder

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["pictures", "run"])
    parser.add_argument("--only", type=int, nargs="+", help="only these move numbers")
    args = parser.parse_args()
    chosen = [c for c in cases() if not args.only or c["move_number"] in args.only]
    claude = load_config()["claude"]
    client = claude_client() if args.what == "run" else None
    events = EventLog(run_folder(repo_root(), "perception"))
    cell, spend, results = _Workcell(events), SpendTracker(claude["prices_usd_per_mtok"], CAP_USD), []
    for case in chosen:
        cell.set_up(case)
        if client is None:
            print(f"  {case['move_number']}. {case['answer']}: true picture", flush=True)
            continue
        results.append(run_case(client, claude, case, cell.hand, events, spend))
        r = results[-1]
        print(f"  {r['move_number']}. white played {r['answer']}, Claude said {r['said']}"
              f"{'' if r['right'] else '  <-- WRONG'} after looking at {', '.join(r['looks']) or 'nothing'}"
              f" {r['detail']}  (${spend.total_usd:.2f})", flush=True)
        if r["status"] in ("spend_cap", "api_error"):
            break
    if client is None:
        print(f"PASS {len(chosen)} true pictures")
        rclpy.try_shutdown()
        return
    (events.directory / "results.json").write_text(json.dumps(results, indent=1))
    right, total = score(results)
    passed = total == len(chosen) and right >= NEEDED * total
    print(f"{'PASS' if passed else 'FAIL'} {right}/{total}, ${spend.total_usd:.2f}, log in {events.directory}")
    rclpy.try_shutdown()
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
