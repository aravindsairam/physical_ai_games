"""Which physical piece stands on which square. No third-party imports: the sim uses this too.

A kind is a python-chess style symbol: uppercase white, lowercase black.
"""
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
KINDS = "pnbrqkPNBRQK"
FILES = "abcdefgh"


def fen_to_squares(fen: str) -> dict[str, str]:
    """{"e1": "K", ...}; ValueError on a malformed board field."""
    rows = fen.split(" ")[0].split("/")
    if len(rows) != 8:
        raise ValueError(f"expected 8 ranks in {fen!r}")
    squares = {}
    for rank, row in zip(range(8, 0, -1), rows):
        column = 0
        for symbol in row:
            if symbol in "12345678":
                column += int(symbol)
            elif symbol in KINDS and column < 8:
                squares[f"{FILES[column]}{rank}"] = symbol
                column += 1
            else:
                raise ValueError(f"bad rank {row!r} in {fen!r}")
        if column != 8:
            raise ValueError(f"rank {row!r} does not have 8 squares")
    return squares


def initial_inventory() -> list[tuple[str, str]]:
    """(piece_id, kind) for the 32 pieces and one spare queen of each colour."""
    pieces = [(f"{kind}_{square}", kind) for square, kind in fen_to_squares(START_FEN).items()]
    return pieces + [("q_spare", "q"), ("Q_spare", "Q")]


def plan_placement(fen: str, inventory) -> tuple[dict[str, str], list[str]]:
    """({piece_id: square}, unplaced ids). Pieces stay on their home square when it holds their kind."""
    squares = fen_to_squares(fen)
    placed = {}
    for piece_id, kind in inventory:
        home = piece_id.split("_", 1)[1]
        if squares.get(home) == kind:
            placed[piece_id] = home
            del squares[home]
    for square, kind in sorted(squares.items()):
        piece_id = next((i for i, k in inventory if k == kind and i not in placed), None)
        if piece_id is None:
            raise ValueError(f"not enough {kind!r} pieces for {fen!r}")
        placed[piece_id] = square
    return placed, [i for i, _ in inventory if i not in placed]
