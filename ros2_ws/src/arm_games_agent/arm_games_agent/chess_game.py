"""The game: the owner types white's moves, Claude plays black with the arm."""
from typing import Callable

from arm_games_skills.world_client import WorldError

from .chess_moves import parse_move, white_move_to_world_commands
from .chess_prompt import build_turn_message
from .claude_loop import ClaudeLoop, TurnResult
from .console import ASK_MOVE, ASK_RETRY

NOT_LEGAL = "not a legal move, try again"
MAX_ARBITER_RESETS = 3          # in one turn, before the owner is asked: each one starts a new paid conversation
HELP = ("Type white's move (e4, Nf3, exd5, O-O, a8=Q or e2e4). Also: reset puts the pieces back on their "
        "official squares, quit ends the game. Both also work while Claude is moving.")


class ChessGame:
    def __init__(self, *, referee, backend, world, skills, events, interrupt,
                 make_loop: Callable[[], ClaudeLoop],
                 read_line: Callable[[str], str], write: Callable[[str], None]):
        self._referee, self._backend, self._world, self._skills = referee, backend, world, skills
        self._events, self._interrupt = events, interrupt
        self._make_loop, self._read_line, self._write = make_loop, read_line, write
        self._sheet_before_white = ""
        self.resets = 0

    def run(self) -> str:
        """Returns "1-0", "0-1", "1/2-1/2", "black resigned" or "quit"."""
        while True:
            if not self._ask_white():
                return "quit"
            if self._referee.result() is None:
                self.play_black()
            if self._interrupt.quit:
                return "quit"
            result = "black resigned" if self._backend.resigned else self._referee.result()
            if result is not None:
                self._events.emit("game_over", result=result)
                return result

    def play_white(self, text: str) -> bool:
        """False, with nothing changed, if the text is not a move we can play."""
        board = self._referee.board
        try:
            move = parse_move(board, text)
            commands = white_move_to_world_commands(board, move)
        except ValueError:
            return False
        if not self._referee.has_queen_for(move):
            return False
        self._sheet_before_white = self._referee.score_sheet()
        self._referee.push_white(text)
        self._events.emit("white_move", san=self._referee.last_white_san(), score_sheet=self._referee.score_sheet())
        try:
            for name, args in commands:
                self._world.send(name, **args)
        except WorldError as error:
            self._write(f"The piece did not glide ({error}); putting the board in order.")
            self.reset_board()
        return True

    def play_black(self) -> None:
        """Run Claude's turn, again from the top after a reset, until it is accepted or the game stops."""
        called = 0                              # how often Claude has called the arbiter this turn
        while True:
            self._backend.start_turn()
            self._referee.forget_announcement()
            self._interrupt.reset = False
            move_number = self._referee.board.fullmove_number
            self._events.emit("turn_start", move_number=move_number)
            message = build_turn_message(move_number=move_number, score_sheet=self._sheet_before_white,
                                         notes=self._backend.notes)
            self._interrupt.active = True
            try:
                result = self._make_loop().run_turn(message)
            finally:
                self._interrupt.active = False
            if self._interrupt.quit or self._backend.resigned:
                return
            if self._interrupt.reset:           # the owner pressed the button
                self.reset_board()
                continue
            if self._backend.reset_requested:
                called += 1
                if called > MAX_ARBITER_RESETS:
                    result = TurnResult("too_many_resets", result.tool_calls, "Claude keeps asking for a reset")
            if result.status != "ended":
                if not self._pause(result):
                    return
                called = 0
                self.reset_board()
            elif self._backend.reset_requested:
                self.reset_board()
            else:
                sheet = self._referee.score_sheet()
                self._events.emit("black_move", san=sheet.split()[-1], score_sheet=sheet)
                self._write(f"Black played {sheet.split()[-1]}")
                self._skills.run("home")
                return

    def reset_board(self) -> None:
        """Put every piece where the official position says. Never plays a move for anyone."""
        self._skills.run("reset")
        self._world.send("set_position", fen=self._referee.board.fen())
        self.resets += 1
        self._events.emit("reset", total=self.resets)

    def _ask_white(self) -> bool:
        while True:
            text = self._read_line(ASK_MOVE).strip()
            word = text.lower()
            if word == "quit":
                return False
            if word == "help":
                self._write(HELP)
            elif word == "reset":
                self.reset_board()
            elif self.play_white(text):
                return True
            else:
                self._write(NOT_LEGAL)

    def _pause(self, result) -> bool:
        """Ask the owner what to do. True to try the turn again."""
        self._events.emit("paused", status=result.status, detail=result.detail)
        self._write(f"Claude's turn stopped: {result.status}. {result.detail}".strip())
        while True:
            answer = self._read_line(ASK_RETRY).strip().lower()
            if answer == "retry":
                return True
            if answer == "quit":
                self._interrupt.quit = True
                return False
