"""What each cube tool really does. This is the boundary of the honesty line.

It reads the simulator's ground truth in one place only, to let the referee say whether the
cube is solved. Everything else Claude gets is a picture, a fixed text, or its own words back.
"""
from functools import wraps

import cv2
import numpy as np
from arm_games_common.cube_model import FACE_OF_COLOUR, is_solved, turn
from arm_games_common.cube_views import VIEWS, upright
from arm_games_skills.world_client import StaleWorldState

from .camera_client import CameraTimeout
from .claude_loop import ToolOutput
from .cube_solver import InvalidCube, faces_to_facelets, format_turns, solve_facelets
from .cube_tools import ACCEPTED, HELP_REPLY, NOT_SOLVED, NOT_VALID, OWNER_RESET_REPLY, STOPPED_REPLY
from .ground_truth import cube_facelets

NO_IMAGE = "camera did not return an image"
QUARTERS = {"cw": 1, "ccw": -1, "half": 2}
SLOW_SKILL_S = 400.0


def _unless_owner_interrupts(tool):
    """When the owner has pressed a button, the next tool does that instead."""
    @wraps(tool)
    def guarded(self, *args, **kwargs):
        if self._interrupt.quit:
            return ToolOutput(STOPPED_REPLY, ends_turn=True)
        if self._interrupt.reset:
            self._interrupt.reset = False
            self._put_back()
            return ToolOutput(OWNER_RESET_REPLY)
        return tool(self, *args, **kwargs)
    return guarded


class RealCubeBackend:
    def __init__(self, *, skills, camera, world, events, interrupt):
        self._skills, self._camera, self._world = skills, camera, world
        self._events, self._interrupt = events, interrupt
        self._reading: str | None = None        # the cube as Claude read it, followed through its turns
        self.interventions = self.turns = 0
        self.solved = False

    @_unless_owner_interrupts
    def look(self, where: str) -> ToolOutput:
        held = self._run("look_at", where=where)
        if held.is_error:
            return held
        view = VIEWS[where]
        try:
            raw = self._camera.grab(f"{view.arm}_hand")
        except CameraTimeout:
            return ToolOutput(NO_IMAGE, is_error=True)
        picture = upright(where, cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR))
        return ToolOutput(f"the {where} face; above it in the picture is the {view.above} face",
                          images_png=[cv2.imencode(".png", picture)[1].tobytes()])

    @_unless_owner_interrupts
    def fetch_cube(self) -> ToolOutput:
        return self._run("fetch_cube")

    @_unless_owner_interrupts
    def roll_cube(self, arm: str, direction: str) -> ToolOutput:
        return self._run("roll_cube", arm=arm, direction=direction)

    @_unless_owner_interrupts
    def solve_cube(self, faces: list) -> ToolOutput:
        try:
            facelets = faces_to_facelets(faces)
            turns = solve_facelets(facelets)
        except InvalidCube:
            return ToolOutput(NOT_VALID)
        self._show(facelets)
        return ToolOutput("turns: " + format_turns(turns))

    @_unless_owner_interrupts
    def tell_robot(self, left: str, right: str) -> ToolOutput:
        return self._run("know_cube", left=left, right=right)

    @_unless_owner_interrupts
    def turn_face(self, colour: str, direction: str) -> ToolOutput:
        out = self._run("turn_face", colour=colour, direction=direction)
        if not out.is_error:
            self.turns += 1
            if self._reading is not None:
                self._show(turn(self._reading, FACE_OF_COLOUR[colour], QUARTERS[direction]))
        return out

    @_unless_owner_interrupts
    def declare_solved(self) -> ToolOutput:
        try:
            facelets = cube_facelets(self._world.objects())
        except StaleWorldState:
            facelets = None
        self.solved = facelets is not None and is_solved(facelets)
        return ToolOutput(ACCEPTED if self.solved else NOT_SOLVED, ends_turn=self.solved)

    @_unless_owner_interrupts
    def say(self, text: str) -> ToolOutput:
        self._events.emit("say", text=text)
        return ToolOutput("ok")

    @_unless_owner_interrupts
    def ask_for_help(self, reason: str) -> ToolOutput:
        self._put_back()
        return ToolOutput(HELP_REPLY)

    def _run(self, name: str, **args) -> ToolOutput:
        result = self._skills.run(name, timeout_s=SLOW_SKILL_S, **args)
        return ToolOutput(result.message, is_error=not result.ok)

    def _show(self, facelets: str) -> None:
        self._reading = facelets
        self._events.emit("cube", facelets=facelets)

    def _put_back(self) -> None:
        self._skills.run("reset", timeout_s=SLOW_SKILL_S)       # hands off first
        self._world.send("reset_cube")
        self.interventions += 1
        self._events.emit("reset", total=self.interventions)
