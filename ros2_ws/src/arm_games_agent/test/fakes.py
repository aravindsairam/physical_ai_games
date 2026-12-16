"""Stand-ins for the robot, the cameras and the simulated world."""
import dataclasses

from fake_claude import PNG

from arm_games_agent.camera_client import CameraTimeout
from arm_games_agent.chess_tools import TOOL_NAMES
from arm_games_agent.claude_loop import ToolOutput
from arm_games_common.geometry import BoardGeometry
from arm_games_skills.pick_place import SkillResult
from arm_games_skills.world_client import StaleWorldState

G = BoardGeometry(square=0.040, near_edge_x=0.16, board_z=0.0, tray_origin=(0.06, -0.24, 0.0),
                  tray_pitch=0.04, tray_cols=4, spare_queen=(0.06, 0.24, 0.0))


class FakeSkills:
    def __init__(self, results=()):
        self.calls, self.results = [], list(results)

    def run(self, name, timeout_s=120.0, **args):
        self.calls.append((name, args))
        return self.results.pop(0) if self.results and name != "home" else SkillResult(True, "done")


class FakeCamera:
    def __init__(self, timeout=False):
        self.timeout, self.grabbed = timeout, []

    def grab(self, view, timeout_s=5.0):
        self.grabbed.append(view)
        if self.timeout:
            raise CameraTimeout(view)
        return PNG


class FakeWorld:
    """Holds a board as {square: kind}; referee code reads it as simulator objects."""

    def __init__(self, squares=None, stale=False):
        self.squares, self.stale, self.sent = dict(squares or {}), stale, []

    def send(self, name, timeout_s=30.0, **args):
        self.sent.append((name, args))

    def objects(self, max_age_s=1.0):
        if self.stale:
            raise StaleWorldState("old")
        return [{"id": f"{kind}_{square}", "kind": kind, "xyz": list(G.square_center(square)),
                 "quat_xyzw": [0, 0, 0, 1], "up_z": 1.0} for square, kind in self.squares.items()]


class FakeInterrupt:
    def __init__(self):
        self.reset = self.quit = False


class FakeEvents:
    def __init__(self):
        self.emitted = []

    def emit(self, kind, **data):
        self.emitted.append({"kind": kind, **data})

    def kinds(self):
        return [e["kind"] for e in self.emitted]


class FakeBackend:
    """Answers every tool with its own name and arguments."""

    def __getattr__(self, name):
        if name not in TOOL_NAMES:
            raise AttributeError(name)
        return lambda **args: ToolOutput(f"{name} {args}")
