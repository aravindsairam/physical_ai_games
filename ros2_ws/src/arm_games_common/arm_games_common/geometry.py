"""Chess workcell geometry.

Frame: the arm's base_link is the origin, +x points from the robot across the
board, +y is the robot's left, +z is up. Rank 8 is nearest the robot and file a
is on its right (negative y).
"""
import math
from dataclasses import dataclass

PIECE_LETTER = {"pawn": "p", "rook": "r", "knight": "n", "bishop": "b", "queen": "q", "king": "k"}
# Metres, for a 0.040 square.
PIECE_HEIGHT = {"p": 0.035, "r": 0.040, "n": 0.045, "b": 0.052, "q": 0.060, "k": 0.067}
PIECE_BASE_DIAMETER = {"p": 0.022, "r": 0.026, "n": 0.026, "b": 0.026, "q": 0.028, "k": 0.030}
# Widest part between the fingers, above the fingertips. The base is wider but lies below them.
PIECE_GRIP_WIDTH = {"p": 0.013, "r": 0.019, "n": 0.010, "b": 0.014, "q": 0.017, "k": 0.017}
REFERENCE_SQUARE = 0.040
GRIP_FRACTION = 0.65
FILES = "abcdefgh"
RANKS = "12345678"


@dataclass(frozen=True)
class BoardGeometry:
    square: float
    near_edge_x: float
    board_z: float
    tray_origin: tuple[float, float, float]
    tray_pitch: float
    tray_cols: int
    spare_queen: tuple[float, float, float]

    @classmethod
    def from_config(cls, cfg: dict) -> "BoardGeometry":
        board = cfg["board"]
        board_z = -cfg["sim"]["riser_height"] + board["thickness"]
        return cls(
            square=board["square"],
            near_edge_x=board["near_edge_x"],
            board_z=board_z,
            tray_origin=(*board["tray_origin"], board_z),
            tray_pitch=board["tray_pitch"],
            tray_cols=board["tray_cols"],
            spare_queen=(*board["spare_queen"], board_z),
        )

    @property
    def scale(self) -> float:
        return self.square / REFERENCE_SQUARE

    def square_center(self, square: str) -> tuple[float, float, float]:
        if len(square) != 2 or square[0] not in FILES or square[1] not in RANKS:
            raise ValueError(f"not a square: {square!r}")
        x = self.near_edge_x + (8 - int(square[1]) + 0.5) * self.square
        y = (FILES.index(square[0]) - 3.5) * self.square
        return (x, y, self.board_z)

    def square_at(self, x: float, y: float) -> str | None:
        row = math.floor((x - self.near_edge_x) / self.square)
        col = math.floor(y / self.square) + 4
        if 0 <= row < 8 and 0 <= col < 8:
            return f"{FILES[col]}{8 - row}"
        return None

    def tray_slot(self, index: int) -> tuple[float, float, float]:
        """Slots fill along +x, then step toward -y."""
        row, col = divmod(index, self.tray_cols)
        x, y, z = self.tray_origin
        return (x + col * self.tray_pitch, y - row * self.tray_pitch, z)

    def piece_height(self, letter: str) -> float:
        return PIECE_HEIGHT[letter] * self.scale

    def base_diameter(self, letter: str) -> float:
        return PIECE_BASE_DIAMETER[letter] * self.scale

    def grip_width(self, letter: str) -> float:
        return PIECE_GRIP_WIDTH[letter] * self.scale

    def grip_height(self, letter: str) -> float:
        return self.piece_height(letter) * GRIP_FRACTION
