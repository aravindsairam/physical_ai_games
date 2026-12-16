"""The game as the web page shows it, and the page's buttons as answers to the game."""
import chess


class GameView:
    def __init__(self, referee, console):
        self._referee, self._console = referee, console
        self.outcome: str | None = None          # what the game returned, once it is over
        self.refresh()

    def refresh(self, _event=None) -> None:
        """Take a new snapshot. Called by the game's own thread, so never in the middle of a move."""
        board = self._referee.board
        legal = {}
        if board.turn == chess.WHITE:
            for move in filter(self._referee.has_queen_for, board.legal_moves):
                targets = legal.setdefault(chess.square_name(move.from_square), set())
                targets.add(chess.square_name(move.to_square))
        last = board.move_stack[-1] if board.move_stack else None
        self._snapshot = {
            "fen": board.fen(),
            "legal": {square: sorted(targets) for square, targets in legal.items()},
            "last_move": last and [chess.square_name(last.from_square), chess.square_name(last.to_square)],
            "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
            "result": self._referee.result(),
        }

    def state(self) -> dict:
        return {**self._snapshot, "asking": self._console.asking, "outcome": self.outcome}

    def act(self, request) -> bool:
        """Do what the page asks, if the game is waiting for it."""
        do = request.get("do") if isinstance(request, dict) else None
        if do == "move":
            uci = self._as_uci(request.get("from"), request.get("to"))
            return uci is not None and self._console.offer(uci, to="move")
        if do in ("reset", "quit"):
            return self._console.offer(do)
        if do in ("retry", "new"):
            return self._console.offer(do, to=do)
        return False

    def _as_uci(self, start, end) -> str | None:
        """The move in UCI, promoting to a queen, or None if it is not legal now."""
        snapshot = self._snapshot
        if not isinstance(start, str) or not isinstance(end, str) or end not in snapshot["legal"].get(start, []):
            return None
        pawn = chess.Board(snapshot["fen"]).piece_type_at(chess.parse_square(start)) == chess.PAWN
        return start + end + ("q" if pawn and end[1] == "8" else "")
