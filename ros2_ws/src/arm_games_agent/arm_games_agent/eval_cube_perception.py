"""Can Claude read a scrambled cube from the hand cameras' pictures?

collect   saves the pictures of five scrambled cubes from the running simulator. Free.
run       PAID: gives them to the real Claude, which looks and rolls the cube as in a real run.
"""
import argparse
import json
from pathlib import Path

from arm_games_common.cube_model import COLOUR_OF_FACE, SOLVED, apply_moves, scramble_moves
from arm_games_common.cube_views import VIEWS

from .claude_loop import ToolOutput
from .cube_solver import InvalidCube, _solver_layout, faces_to_facelets, format_turns, solve_facelets
from .cube_tools import NOT_VALID, build_cube_tools

SEEDS = range(1, 6)
SCRAMBLE = 20
PASS_MARK = 4
MAX_CALLS = 40
ONLY_READ = ("For this exercise only the reading counts: find out all 54 stickers and give them to solve_cube. The arms "
             "can roll the cube by half turns only, and you will not turn any faces.")


def case_passes(attempts: list[tuple[bool, bool]]) -> bool:
    """Each attempt is (a valid cube, the true cube). A second try counts only after "not a valid cube"."""
    if not attempts:
        return False
    (valid, right), later = attempts[0], attempts[1:]
    return right or (not valid and bool(later) and later[0][1])


def wrong_stickers(faces, truth: str) -> list[str] | None:
    """Which stickers were misread, in words; None if the reading is not six faces at all."""
    try:
        read = dict(_solver_layout(face) for face in faces)
        facelets = "".join(read[f] for f in "URFDLB")
    except (InvalidCube, KeyError, TypeError, ValueError):
        return None
    return [f"{COLOUR_OF_FACE['URFDLB'[i // 9]]} face, sticker {i % 9 + 1}: {COLOUR_OF_FACE[a]} for {COLOUR_OF_FACE[b]}"
            for i, (a, b) in enumerate(zip(facelets, truth)) if a != b]


class ReplayBackend:
    """Looks and rolls answered from saved pictures, word for word as in a real run."""

    def __init__(self, folder: Path, truth: str):
        self._folder, self._truth = Path(folder), truth
        self._rolled = {"right": 0, "left": 0}
        self.attempts: list[tuple[bool, bool]] = []
        self.misread: list = []

    def look(self, where: str) -> ToolOutput:
        name = f"r{self._rolled['right']}l{self._rolled['left']}_{where}.png"
        return ToolOutput(f"the {where} face; above it in the picture is the {VIEWS[where].above} face",
                          images_png=[(self._folder / name).read_bytes()])

    def roll_cube(self, arm: str, direction: str) -> ToolOutput:
        self._rolled[arm] ^= 1
        return ToolOutput("done")

    def solve_cube(self, faces) -> ToolOutput:
        self.misread.append(wrong_stickers(faces, self._truth))
        try:
            facelets = faces_to_facelets(faces)
            turns = solve_facelets(facelets)
        except InvalidCube:
            self.attempts.append((False, False))
            return ToolOutput(NOT_VALID, ends_turn=len(self.attempts) == 2)
        self.attempts.append((True, facelets == self._truth))
        return ToolOutput("turns: " + format_turns(turns), ends_turn=True)

    def say(self, text: str) -> ToolOutput:
        return ToolOutput("ok")


def eval_tools(backend) -> list:
    tools = [t for t in build_cube_tools(backend) if t.name in ("look", "roll_cube", "solve_cube", "say")]
    for tool in tools:
        if tool.name == "roll_cube":
            properties = tool.input_schema["properties"]
            half = {**properties["direction"], "enum": ["half"]}
            tool.input_schema = {**tool.input_schema, "properties": {**properties, "direction": half}}
    return tools


def collect(out: Path) -> None:
    """Every picture is checked against the true cube before it is kept."""
    import cv2
    import numpy as np
    from arm_games_common.config import load_config
    from arm_games_skills.skill_client import SkillClient
    from arm_games_skills.world_client import WorldClient

    from .camera_client import CameraClient
    from .console import Interrupt
    from .cube_backend import RealCubeBackend
    from .cube_picture_audit import read_upright, true_rows
    from .events import EventLog
    from .runtime import start_node

    node, size = start_node("eval_cube_collect"), load_config()["cube"]["size"]
    world, skills = WorldClient(node), SkillClient(node)
    for seed in SEEDS:
        folder, truth = out / f"cube_{seed}", apply_moves(SOLVED, scramble_moves(SCRAMBLE, seed))
        folder.mkdir(parents=True, exist_ok=True)
        hands = RealCubeBackend(skills=skills, camera=CameraClient(node, settle_s=1.5), world=world,
                                events=EventLog(folder / "log"), interrupt=Interrupt())
        skills.run("reset", timeout_s=120.0)
        world.send("set_cube", facelets=truth)
        # Four half turns visit every way the cube can lie and come back to the first.
        for right, left, roll in ((0, 0, "right"), (1, 0, "left"), (1, 1, "right"), (0, 1, "left")):
            for where in VIEWS:
                picture = hands.look(where)
                if picture.is_error:
                    raise SystemExit(f"look {where}: {picture.text}")
                png = picture.images_png[0]
                shown = read_upright(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR), where, size)
                if shown != true_rows(truth, where, right, left):
                    raise SystemExit(f"the picture r{right}l{left}_{where} does not show the cube as it is: {shown}")
                (folder / f"r{right}l{left}_{where}.png").write_bytes(png)
            done = hands.roll_cube(roll, "half")
            if done.is_error:
                raise SystemExit(f"roll {roll}: {done.text}")
        if world.objects()[0]["facelets"] != truth:
            raise SystemExit("the cube changed while it was rolled")
        (folder / "case.json").write_text(json.dumps({"facelets": truth, "seed": seed}))
        print(f"cube {seed}: 16 true pictures", flush=True)


def run(folder: Path, only: list[int]) -> None:
    from arm_games_common.config import load_config, repo_root

    from .claude_loop import ClaudeLoop
    from .cube_prompt import CUBE_SYSTEM_PROMPT, build_start_message
    from .events import EventLog
    from .runtime import claude_client, run_folder
    from .spend import SpendTracker

    claude, client = load_config()["claude"], claude_client()
    spend = SpendTracker(claude["prices_usd_per_mtok"], claude["spend_cap_usd"])
    log = run_folder(repo_root(), "cube-reading")
    passed, cases = 0, [c for c in sorted(folder.glob("cube_*")) if not only or int(c.name.split("_")[1]) in only]
    for case in cases:
        truth = json.loads((case / "case.json").read_text())["facelets"]
        backend = ReplayBackend(case, truth)
        loop = ClaudeLoop(client, model=claude["model"], effort=claude["effort"], max_tokens=claude["max_tokens"],
                          system=CUBE_SYSTEM_PROMPT, tools=eval_tools(backend), max_tool_calls=MAX_CALLS,
                          events=EventLog(log / case.name), spend=spend)
        result = loop.run_turn([*build_start_message(), {"type": "text", "text": ONLY_READ}])
        good = case_passes(backend.attempts)
        passed += good
        print(f"{case.name}: {'ok' if good else 'FAIL'} after {result.tool_calls} calls ({result.status}{' ' + result.detail if result.detail else ''}), "
              f"attempts {backend.attempts}, misread {backend.misread}, ${spend.total_usd:.2f} so far", flush=True)
        if result.status in ("api_error", "spend_cap"):
            break
    enough = passed >= min(PASS_MARK, len(cases))
    print(f"{'PASS' if enough else 'FAIL'} {passed}/{len(cases)}, ${spend.total_usd:.2f}, log in {log}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("collect", "run"))
    parser.add_argument("--set", type=Path, default=Path("recordings/cube-reading-set"))
    parser.add_argument("--only", type=int, nargs="*", default=[], help="cube numbers, default all")
    args = parser.parse_args()
    if args.command == "collect":
        collect(args.set)
    else:
        run(args.set, args.only)


if __name__ == "__main__":
    main()
