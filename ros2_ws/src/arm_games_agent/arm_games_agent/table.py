"""What every game program needs: the robot, the cameras, the keyboard, the page, and Claude."""
import argparse
import threading
import webbrowser

import rclpy
from arm_games_common.config import load_config
from arm_games_skills.skill_client import SkillClient
from arm_games_skills.world_client import WorldClient

from .camera_client import CameraClient
from .claude_loop import ClaudeLoop
from .console import ASK_NEW, Console, Interrupt
from .live_camera import LiveCamera
from .overlay_server import serve
from .runtime import claude_client, start_node

PORT = 8765


def say(text: str) -> None:
    print(text, flush=True)


class Table:
    """What stays the same from game to game: the robot, the cameras, the keyboard and the page."""

    def __init__(self, client, cfg: dict, node, live_views: list[str]):
        self.client, self.cfg = client, cfg
        self.skills, self.world = SkillClient(node), WorldClient(node)
        self.camera = CameraClient(node, settle_s=1.5)
        self.interrupt = Interrupt()
        self.console = Console(self.interrupt, write=say, end_means_quit=False)
        self.run, self.view = None, None
        self.server = serve(None, PORT, find_run=lambda: self.run, view=self, live=LiveCamera(node, live_views))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    # The page talks to whichever game is on.
    def state(self) -> dict:
        return {**self.view.state(), "busy": self.interrupt.active} if self.view else {}

    def act(self, request) -> bool:
        return self.view is not None and self.view.act(request)


def open_page_unless_open(server, url: str, wait_s: float = 6.0) -> None:
    """Tabs left open from an earlier game come back by themselves; only open one if none does."""
    def check():
        if not server.page_seen:
            webbrowser.open(url)
    timer = threading.Timer(wait_s, check)
    timer.daemon = True
    timer.start()


def make_loop_factory(table: Table, *, system: str, tools, max_tool_calls: int, events, spend):
    """A function that starts a fresh conversation, past the spend cap if the owner chose to go on."""
    claude = table.cfg["claude"]

    def make_loop():
        if spend.over_cap():
            spend.cap_usd = spend.total_usd + claude["spend_cap_usd"]
            say(f"Going on past the spend cap; the next stop is at ${spend.cap_usd:.2f}.")
        return ClaudeLoop(table.client, model=claude["model"], effort=claude["effort"], max_tokens=claude["max_tokens"],
                          system=system, tools=tools, max_tool_calls=max_tool_calls, events=events, spend=spend)
    return make_loop


def run_table(client, *, node_name: str, live_views: list[str], welcome: str, play_one) -> None:
    """Serve the page and play until the owner has had enough."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true", help="open the page in the browser")
    args, _ = parser.parse_known_args()
    client, cfg = client or claude_client(), load_config()
    table = Table(client, cfg, start_node(node_name), live_views)
    url = f"http://localhost:{PORT}"
    say(f"{welcome.format(model=cfg['claude']['model'])} {url}\nCtrl-C in this window closes everything.")
    if args.open:
        open_page_unless_open(table.server, url)
    table.console.start()
    try:
        while True:
            play_one(table)
            answer = ""
            while answer not in ("new", "quit"):
                answer = table.console.read_line(ASK_NEW).strip().lower()
            if answer == "quit":
                break
    except KeyboardInterrupt:
        pass
    table.server.shutdown()
    rclpy.try_shutdown()
