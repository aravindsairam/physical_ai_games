"""What is really there, from the simulator. For the referee only.

Claude-facing modules must never import this.
"""
import math

from arm_games_common.geometry import BoardGeometry

ON_SQUARE_TOLERANCE = 0.4          # fraction of a square, from the square centre
UPRIGHT_MIN_UP_Z = 0.966           # cos 15 degrees
HEIGHT_TOLERANCE = 0.01


def physical_board(objects: list[dict], geom: BoardGeometry) -> dict[str, str]:
    """{square: kind} for pieces that stand upright on a square."""
    board = {}
    for piece in objects:
        x, y, z = piece["xyz"]
        square = geom.square_at(x, y)
        if square is None or piece["up_z"] < UPRIGHT_MIN_UP_Z or abs(z - geom.board_z) > HEIGHT_TOLERANCE:
            continue
        centre = geom.square_center(square)
        if math.dist((x, y), centre[:2]) <= ON_SQUARE_TOLERANCE * geom.square:
            board[square] = piece["kind"]
    return board


def cube_facelets(objects: list[dict]) -> str | None:
    """The cube's 54 stickers, or None without a cube."""
    return next((o["facelets"] for o in objects if o["kind"] == "cube"), None)
