"""The arbiter: keeps the official position and answers with one of a few fixed words."""
import chess

from .chess_moves import AmbiguousMove, parse_move

CORRECT, INCORRECT, LEGAL, ILLEGAL = "correct", "incorrect", "legal", "illegal"
NO_QUEEN_LEFT = "no queen is left for a promotion, play another move"
AMBIGUOUS = "ambiguous, name the square it came from"
ACCEPTED, MISMATCH, ANNOUNCE_FIRST = "accepted", "board does not match your move", "announce your move first"


class ChessReferee:
    def __init__(self, fen: str = chess.STARTING_FEN):
        self.board = chess.Board(fen)
        self._sans: list[str] = []
        self._first_is_black = self.board.turn == chess.BLACK
        self._before_white: chess.Board | None = None
        self._pending: chess.Move | None = None

    def push_white(self, text: str) -> chess.Move:
        if self.board.turn != chess.WHITE:
            raise ValueError("it is not white's turn")
        move = parse_move(self.board, text)
        if not self.has_queen_for(move):
            raise ValueError(NO_QUEEN_LEFT)
        self._before_white = self.board.copy()
        self._play(move)
        return move

    def last_white_san(self) -> str:
        if self._before_white is None:
            raise ValueError("white has not moved yet")
        return self._before_white.san(self._white_move())

    def check_report(self, text: str) -> str:
        """Compare with white's last move, read in the position it was played from."""
        try:
            return CORRECT if self._as_seen(text) == self._white_move() else INCORRECT
        except AmbiguousMove:
            return AMBIGUOUS
        except (ValueError, AttributeError):
            return INCORRECT

    def _as_seen(self, text: str) -> chess.Move:
        """White's move as reported; "a8" will do for a pawn that became a queen there."""
        try:
            return parse_move(self._before_white, text)
        except AmbiguousMove:
            raise
        except ValueError:
            for ending in ("=Q", "q"):
                try:
                    return parse_move(self._before_white, text.strip().rstrip("+#") + ending)
                except ValueError:
                    continue
            raise

    def announce(self, text: str) -> str:
        try:
            move = parse_move(self.board, text)
        except AmbiguousMove:
            return AMBIGUOUS
        except ValueError:
            return ILLEGAL
        if self.board.turn != chess.BLACK or move.promotion not in (None, chess.QUEEN):
            return ILLEGAL
        if not self.has_queen_for(move):
            return NO_QUEEN_LEFT
        self._pending = move
        return LEGAL

    def has_queen_for(self, move: chess.Move) -> bool:
        """There are two queens of each colour. The robot can only fetch the spare one, so black promotes once."""
        if move.promotion is None:
            return True
        side = self.board.turn
        spare_used = side == chess.BLACK and any("=" in san for san in self._sans[0 if self._first_is_black else 1::2])
        return len(self.board.pieces(chess.QUEEN, side)) < 2 and not spare_used

    def forget_announcement(self) -> None:
        self._pending = None

    def expected_after_pending(self) -> dict[str, str]:
        if self._pending is None:
            raise ValueError("no move has been announced")
        after = self.board.copy()
        after.push(self._pending)
        return {chess.square_name(s): p.symbol() for s, p in after.piece_map().items()}

    def end_turn(self, physical: dict[str, str]) -> str:
        if self._pending is None:
            return ANNOUNCE_FIRST
        if physical != self.expected_after_pending():
            return MISMATCH
        self._play(self._pending)
        self._pending = None
        return ACCEPTED

    def score_sheet(self) -> str:
        sans = (["..."] if self._first_is_black else []) + self._sans
        return " ".join(f"{i // 2 + 1}. {' '.join(sans[i:i + 2])}" for i in range(0, len(sans), 2))

    def result(self) -> str | None:
        return self.board.result() if self.board.is_game_over() else None

    def _white_move(self) -> chess.Move:
        return self.board.move_stack[len(self._before_white.move_stack)]

    def _play(self, move: chess.Move) -> None:
        self._sans.append(self.board.san(move))
        self.board.push(move)
