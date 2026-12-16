"""What each chess tool really does. This is the boundary of the honesty line.

It may read the simulator's ground truth, but only to hand it to the referee.
Everything it returns to Claude is a camera image or one of a few fixed texts.
"""
from functools import wraps

from arm_games_skills.world_client import StaleWorldState

from .camera_client import CameraTimeout
from .chess_referee import ACCEPTED, INCORRECT, MISMATCH
from .chess_tools import RESET_REPLY
from .claude_loop import ToolOutput
from .ground_truth import physical_board

REPORTS_BEFORE_REVEAL = 3


def _unless_owner_interrupts(tool):
    """When the owner has typed 'reset' or 'quit', the next tool only ends the turn."""
    @wraps(tool)
    def guarded(self, *args, **kwargs):
        return self._reset_turn() if self._interrupt.reset or self._interrupt.quit else tool(self, *args, **kwargs)
    return guarded


class RealChessBackend:
    def __init__(self, *, referee, skills, camera, world, geom, events, interrupt):
        self._referee, self._skills, self._camera, self._world = referee, skills, camera, world
        self._geom, self._events, self._interrupt = geom, events, interrupt
        self.notes: list[str] = []
        self.misreads = 0
        self.resigned = False
        self.start_turn()

    def start_turn(self) -> None:
        self.reset_requested = False
        self._wrong_reports = 0

    @_unless_owner_interrupts
    def look(self, where: str) -> ToolOutput:
        held = self._run("look_at", where=where)
        if held.is_error:
            return held
        try:
            png = self._camera.grab("hand")
        except CameraTimeout:
            return ToolOutput("camera did not return an image", is_error=True)
        text = "the whole board" if where == "board" else held.text.replace("looking", f"close view of {where}", 1)
        return ToolOutput(text, images_png=[png])

    @_unless_owner_interrupts
    def report_opponent_move(self, move: str) -> ToolOutput:
        reply = self._referee.check_report(move)
        if reply != INCORRECT:
            return ToolOutput(reply)
        self._wrong_reports += 1
        if self._wrong_reports < REPORTS_BEFORE_REVEAL:
            return ToolOutput(INCORRECT)
        if self._wrong_reports == REPORTS_BEFORE_REVEAL:
            self.misreads += 1
            self._events.emit("misread", reported=move, total=self.misreads)
        return ToolOutput(f"{INCORRECT}, white played {self._referee.last_white_san()}")

    @_unless_owner_interrupts
    def announce_move(self, move: str) -> ToolOutput:
        return ToolOutput(self._referee.announce(move))

    @_unless_owner_interrupts
    def pick(self, column: int, row: int, piece: str) -> ToolOutput:
        return self._run("pick", column=column, row=row, piece=piece)

    @_unless_owner_interrupts
    def place(self, square: str) -> ToolOutput:
        return self._run("place", square=square)

    @_unless_owner_interrupts
    def discard(self) -> ToolOutput:
        return self._run("discard")

    @_unless_owner_interrupts
    def take_spare_queen(self) -> ToolOutput:
        return self._run("take_spare_queen")

    @_unless_owner_interrupts
    def end_turn(self) -> ToolOutput:
        try:
            on_the_board = physical_board(self._world.objects(), self._geom)
        except StaleWorldState:
            return ToolOutput(MISMATCH)
        reply = self._referee.end_turn(on_the_board)
        return ToolOutput(reply, ends_turn=reply == ACCEPTED)

    @_unless_owner_interrupts
    def save_note(self, text: str) -> ToolOutput:
        self.notes.append(text)
        return ToolOutput("saved")

    @_unless_owner_interrupts
    def say(self, text: str) -> ToolOutput:
        self._events.emit("say", text=text)
        return ToolOutput("ok")

    @_unless_owner_interrupts
    def call_arbiter(self, reason: str) -> ToolOutput:
        return self._reset_turn()

    @_unless_owner_interrupts
    def resign(self) -> ToolOutput:
        self.resigned = True
        return ToolOutput("ok", ends_turn=True)

    def _run(self, name: str, **args) -> ToolOutput:
        result = self._skills.run(name, **args)
        return ToolOutput(result.message, is_error=not result.ok)

    def _reset_turn(self) -> ToolOutput:
        self.reset_requested = True
        return ToolOutput(RESET_REPLY, ends_turn=True)
