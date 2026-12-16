"""Turn a chess move into what the world (white) or the robot (black) has to do."""
import chess

PIECE_WORD = {chess.PAWN: "pawn", chess.ROOK: "rook", chess.KNIGHT: "knight",
              chess.BISHOP: "bishop", chess.QUEEN: "queen", chess.KING: "king"}
ONLY_QUEENS = "only promotion to a queen is supported"


class AmbiguousMove(ValueError):
    """More than one piece can make the move as written."""


def parse_move(board: chess.Board, text: str) -> chess.Move:
    """SAN or UCI; ValueError if it is not a legal move here."""
    text = text.strip()
    try:
        move = board.parse_san(text)
    except chess.AmbiguousMoveError as error:
        raise AmbiguousMove(text) from error
    except ValueError:
        move = chess.Move.from_uci(text.lower())
    if not move or move not in board.legal_moves:
        raise ValueError(f"not a legal move: {text!r}")
    return move


def captured_square(board: chess.Board, move: chess.Move) -> int | None:
    if board.is_en_passant(move):
        return chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
    return move.to_square if board.is_capture(move) else None


def rook_squares(board: chess.Board, move: chess.Move) -> tuple[int, int]:
    """Where the rook goes from and to when castling."""
    rank = chess.square_rank(move.from_square)
    files = (7, 5) if board.is_kingside_castling(move) else (0, 3)
    return chess.square(files[0], rank), chess.square(files[1], rank)


def _require_queen(move: chess.Move) -> None:
    if move.promotion not in (None, chess.QUEEN):
        raise ValueError(ONLY_QUEENS)


def white_move_to_world_commands(board: chess.Board, move: chess.Move) -> list[tuple[str, dict]]:
    _require_queen(move)
    name = chess.square_name
    commands = []
    captured = captured_square(board, move)
    if captured is not None:
        commands.append(("capture_glide", {"square": name(captured)}))
    commands.append(("glide", {"from": name(move.from_square), "to": name(move.to_square)}))
    if board.is_castling(move):
        start, end = rook_squares(board, move)
        commands.append(("glide", {"from": name(start), "to": name(end)}))
    if move.promotion:
        commands.append(("replace", {"square": name(move.to_square), "piece": "Q"}))
    return commands


def black_move_to_skill_calls(board: chess.Board, move: chess.Move) -> list[tuple[str, dict]]:
    _require_queen(move)
    name = chess.square_name

    def pick(square):
        return ("pick", {"square": name(square), "piece": PIECE_WORD[board.piece_type_at(square)]})

    calls = []
    captured = captured_square(board, move)
    if captured is not None:
        calls += [pick(captured), ("discard", {})]
    calls.append(pick(move.from_square))
    if move.promotion:
        calls += [("discard", {}), ("take_spare_queen", {})]
    calls.append(("place", {"square": name(move.to_square)}))
    if board.is_castling(move):
        start, end = rook_squares(board, move)
        calls += [pick(start), ("place", {"square": name(end)})]
    return calls
