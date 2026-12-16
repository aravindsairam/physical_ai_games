"""How accurately does Claude point at the foot of a piece? PAID, about a dozen short conversations.

The fingers forgive about 5 mm (see check_pointing). Start the simulator and the launch file first:

    ros2 run arm_games_agent eval_pointing
"""
import json
import math
import statistics
import sys

from .chess_prompt import SYSTEM_PROMPT
from .chess_tools import build_chess_tools
from .claude_loop import ClaudeLoop, ToolOutput
from .events import EventLog
from .spend import SpendTracker

FORGIVEN_MM = 5.0
NEEDED = 0.9
CAP_USD = 3.0
# A middle-game position, so near and far, crowded and free, cream and brown are all covered.
FEN = "r1bq1rk1/ppp2ppp/2n2n2/3pp3/2BPP3/2N2N2/PPP2PPP/R1BQ1RK1 b - - 0 7"
TARGETS = [("d5", "pawn"), ("f6", "knight"), ("a8", "rook"), ("d8", "queen"), ("g8", "king"), ("c8", "bishop"),
           ("e5", "pawn"), ("h7", "pawn"), ("d4", "pawn"), ("c4", "bishop"), ("f3", "knight"), ("a1", "rook")]


class _Pointer:
    def __init__(self, hand):
        self._hand = hand
        self.pointed = None

    def look(self, where: str) -> ToolOutput:
        return self._hand.look(where)

    def pick(self, column: int, row: int, piece: str) -> ToolOutput:
        self.pointed = (column, row)
        return ToolOutput("thank you", ends_turn=True)


def ask_to_point(client, claude: dict, square: str, piece: str, foot, hand, geom, events, spend) -> dict:
    """One conversation: look, then point at this piece. foot is its true (x, y), used only to score."""
    from arm_games_common.hand_camera import spot_under

    pointer = _Pointer(hand)
    tools = [t for t in build_chess_tools(pointer) if t.name in ("look", "pick")]
    loop = ClaudeLoop(client, model=claude["model"], effort=claude["effort"], max_tokens=claude["max_tokens"],
                      system=SYSTEM_PROMPT, tools=tools, max_tool_calls=8, events=events, spend=spend)
    outcome = loop.run_turn([{"type": "text", "text": f"Pick up the {piece} on {square}. Nothing else this time."}])
    result = {"square": square, "piece": piece, "pointed": pointer.pointed, "status": outcome.status,
              "detail": outcome.detail, "error_mm": None}
    if pointer.pointed is not None and hand.camera is not None:
        spot = spot_under(hand.camera, *pointer.pointed, geom.board_z)
        if spot is not None:
            along, across = (1000 * (a - b) for a, b in zip(spot, foot))
            result |= {"along_mm": along, "across_mm": across, "error_mm": math.hypot(along, across)}
    return result


def summary(results: list[dict]) -> tuple[bool, str]:
    errors = [r["error_mm"] for r in results if r["error_mm"] is not None]
    good = sum(e <= FORGIVEN_MM for e in errors)
    text = f"{good}/{len(results)} within {FORGIVEN_MM:.0f} mm"
    if errors:
        text += f", median {statistics.median(errors):.1f} mm, worst {max(errors):.1f} mm"
    return bool(results) and good >= NEEDED * len(results), text


class _Hand:
    """The real hand; remembers where its camera was for each picture."""

    def __init__(self, backend, motion):
        self._backend, self._motion = backend, motion
        self.camera = None

    def look(self, where: str) -> ToolOutput:
        from arm_games_common.hand_camera import camera_from_tcp

        seen = self._backend.look(where)
        if not seen.is_error:
            self.camera = camera_from_tcp(*self._motion.tcp_pose())
        return seen


def main():
    import time

    import rclpy
    from arm_games_common.config import load_config, repo_root
    from arm_games_common.geometry import BoardGeometry
    from arm_games_skills.motion import MotionClient
    from arm_games_skills.skill_client import SkillClient
    from arm_games_skills.world_client import WorldClient

    from .camera_client import CameraClient
    from .chess_backend import RealChessBackend
    from .chess_referee import ChessReferee
    from .console import Interrupt
    from .runtime import claude_client, run_folder, start_node

    cfg, client = load_config(), claude_client()
    claude, geom = cfg["claude"], BoardGeometry.from_config(cfg)
    node = start_node("eval_pointing")
    events = EventLog(run_folder(repo_root(), "pointing"))
    spend, results = SpendTracker(claude["prices_usd_per_mtok"], CAP_USD), []
    world, skills = WorldClient(node), SkillClient(node)
    backend = RealChessBackend(referee=ChessReferee(), skills=skills, world=world, geom=geom, events=events,
                               camera=CameraClient(node, settle_s=1.5), interrupt=Interrupt())
    hand = _Hand(backend, MotionClient(node))
    if not skills.run("reset", new_game=True).ok:
        sys.exit("The robot is not ready. Is the launch file running?")
    world.send("set_position", fen=FEN, spread=True)
    time.sleep(1.0)
    feet = {geom.square_at(*o["xyz"][:2]): o["xyz"][:2] for o in world.objects()}
    for square, piece in TARGETS:
        skills.run("home")
        hand.camera = None
        results.append(ask_to_point(client, claude, square, piece, feet[square], hand, geom, events, spend))
        r = results[-1]
        error = "no answer" if r["error_mm"] is None else \
            f"{r['error_mm']:.1f} mm off (along {r['along_mm']:+.1f}, across {r['across_mm']:+.1f})"
        print(f"  {piece} on {square}: {error} {r['detail']}  (${spend.total_usd:.2f})", flush=True)
        if r["status"] in ("spend_cap", "api_error"):
            break
    skills.run("home")
    (events.directory / "results.json").write_text(json.dumps(results, indent=1))
    ok, text = summary(results)
    print(f"{'PASS' if ok and len(results) == len(TARGETS) else 'FAIL'} {text}, ${spend.total_usd:.2f}, log in {events.directory}")
    rclpy.try_shutdown()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
