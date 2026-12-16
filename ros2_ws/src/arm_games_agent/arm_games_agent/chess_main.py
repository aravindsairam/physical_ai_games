"""Play chess against Claude in the browser. Start the simulator and the launch file first."""
from arm_games_common.config import repo_root
from arm_games_common.geometry import BoardGeometry

from .chess_backend import RealChessBackend
from .chess_game import ChessGame
from .chess_prompt import SYSTEM_PROMPT
from .chess_referee import ChessReferee
from .chess_tools import build_chess_tools
from .events import EventLog
from .game_view import GameView
from .runtime import run_folder
from .spend import SpendTracker
from .table import Table, make_loop_factory, run_table, say

LIVE_VIEWS = ["scene", "wrist"]


def play_one(table: Table) -> None:
    claude, interrupt = table.cfg["claude"], table.interrupt
    interrupt.active = interrupt.reset = interrupt.quit = False
    referee = ChessReferee()
    view = GameView(referee, table.console)
    events = EventLog(run_folder(repo_root(), "chess"), listener=view.refresh)
    spend = SpendTracker(claude["prices_usd_per_mtok"], claude["spend_cap_usd"])
    backend = RealChessBackend(referee=referee, skills=table.skills, camera=table.camera, world=table.world,
                               geom=BoardGeometry.from_config(table.cfg), events=events, interrupt=interrupt)

    make_loop = make_loop_factory(table, system=SYSTEM_PROMPT, tools=build_chess_tools(backend),
                                  max_tool_calls=claude["max_tool_calls_per_turn"], events=events, spend=spend,
                                  should_stop=lambda: interrupt.quit or interrupt.reset)

    events.emit("game_start", model=claude["model"])
    table.run, table.view = events.directory, view
    say("Setting up the board...")
    ready = table.skills.run("reset")
    if not ready.ok:
        raise SystemExit(f"The robot is not ready: {ready.message}. Is the launch file running?")
    table.world.send("set_position", fen=referee.board.fen())
    game = ChessGame(referee=referee, backend=backend, world=table.world, skills=table.skills, events=events,
                     interrupt=interrupt, make_loop=make_loop, read_line=table.console.read_line, write=say)
    result = game.run()
    view.outcome = result
    summary = (f"result: {result}\nmoves: {referee.score_sheet()}\nmisreads: {backend.misreads}\n"
               f"resets: {game.resets}\nspend: ${spend.total_usd:.2f}\n")
    (events.directory / "summary.txt").write_text(summary)
    say(f"\n{summary}Log: {events.directory}")


def main(client=None):
    run_table(client, node_name="chess_game", live_views=LIVE_VIEWS, play_one=play_one,
              welcome="You play white, {model} plays black. Play here:")


if __name__ == "__main__":
    main()
