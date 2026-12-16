"""One solve: scramble the cube, let Claude work, pause when it stops."""
from .console import ASK_RETRY
from .cube_prompt import build_start_message


class CubeRun:
    def __init__(self, *, backend, world, skills, events, interrupt, make_loop, read_line, write):
        self._backend, self._world, self._skills = backend, world, skills
        self._events, self._interrupt = events, interrupt
        self._make_loop, self._read_line, self._write = make_loop, read_line, write

    def run(self, facelets: str) -> str:
        """Returns "solved" or "quit"."""
        self._skills.run("reset", timeout_s=120.0)
        self._world.send("set_cube", facelets=facelets, on_table=True)
        while True:
            self._interrupt.active = True
            self._events.emit("turn_start", title="Claude starts")
            try:
                result = self._make_loop().run_turn(build_start_message())
            finally:
                self._interrupt.active = False
            if self._interrupt.quit:
                return "quit"
            if self._backend.solved:
                self._events.emit("game_over", result="solved")
                self._skills.run("home", timeout_s=120.0)
                return "solved"
            if not self._pause(result):
                return "quit"

    def _pause(self, result) -> bool:
        """Ask the owner what to do. True to go on from the cube as it stands, with a fresh conversation."""
        self._events.emit("paused", status=result.status, detail=result.detail)
        self._write(f"Claude stopped: {result.status}. {result.detail}".strip())
        while True:
            answer = self._read_line(ASK_RETRY).strip().lower()
            if answer in ("retry", "quit"):
                return answer == "retry"
