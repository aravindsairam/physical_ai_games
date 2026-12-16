"""Watch Claude solve a cube with two arms, in the browser. Start the simulator and the launch file first."""
import time

from arm_games_common.config import repo_root
from arm_games_common.cube_model import SOLVED, apply_moves, scramble_moves

from .console import ASK_SCRAMBLE
from .cube_backend import RealCubeBackend
from .cube_prompt import CUBE_SYSTEM_PROMPT
from .cube_run import CubeRun
from .cube_tools import build_cube_tools
from .cube_view import CubeView
from .events import EventLog
from .runtime import run_folder
from .spend import SpendTracker
from .table import Table, make_loop_factory, run_table, say

LIVE_VIEWS = ["scene", "left_live", "right_live"]


def ask_scramble(table: Table) -> int | None:
    """How many random turns the owner wants; None to stop."""
    while True:
        answer = table.console.read_line(ASK_SCRAMBLE).strip().lower()
        if answer == "quit":
            return None
        if answer.isdecimal() and 0 < int(answer) <= 40:
            return int(answer)


def play_one(table: Table) -> None:
    claude, interrupt = table.cfg["claude"], table.interrupt
    interrupt.active = interrupt.reset = interrupt.quit = False
    view = CubeView(table.console)
    events = EventLog(run_folder(repo_root(), "cube"))
    spend = SpendTracker(claude["prices_usd_per_mtok"], claude["spend_cap_usd"])
    backend = RealCubeBackend(skills=table.skills, camera=table.camera, world=table.world, events=events,
                              interrupt=interrupt)
    make_loop = make_loop_factory(table, system=CUBE_SYSTEM_PROMPT, tools=build_cube_tools(backend),
                                  max_tool_calls=table.cfg["cube"]["max_tool_calls"], events=events, spend=spend,
                                  should_stop=lambda: interrupt.quit)     # putting the cube back does not end the run
    events.emit("game_start", model=claude["model"])
    table.run, table.view = events.directory, view
    ready = table.skills.run("reset", timeout_s=120.0)
    if not ready.ok:
        raise SystemExit(f"The robot is not ready: {ready.message}. Is the launch file running?")
    table.world.send("set_cube", facelets=SOLVED)
    turns = ask_scramble(table)
    if turns is None:
        view.outcome = "quit"
        return
    seed = int(time.time())
    began = time.monotonic()
    events.emit("scramble", turns=turns)
    run = CubeRun(backend=backend, world=table.world, skills=table.skills, events=events, interrupt=interrupt,
                  make_loop=make_loop, read_line=table.console.read_line, write=say)
    view.outcome = run.run(apply_moves(SOLVED, scramble_moves(turns, seed)))
    summary = (f"result: {view.outcome}\nscramble: {turns} turns, seed {seed}\nturns made: {backend.turns}\n"
               f"interventions: {backend.interventions}\nminutes: {(time.monotonic() - began) / 60:.1f}\n"
               f"spend: ${spend.total_usd:.2f}\n")
    (events.directory / "summary.txt").write_text(summary)
    say(f"\n{summary}Log: {events.directory}")


def main(client=None):
    run_table(client, node_name="cube_game", live_views=LIVE_VIEWS, play_one=play_one,
              welcome="{model} solves a cube with two arms. Watch here:")


if __name__ == "__main__":
    main()
