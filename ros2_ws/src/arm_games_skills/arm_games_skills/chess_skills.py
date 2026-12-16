"""Chess robot skills.

Pieces are picked up where Claude points in the hand camera's latest picture. Squares, the
tray and the spare queen are put down on or fetched from fixed, measured places.
"""
import math

from arm_games_common.geometry import PIECE_LETTER, BoardGeometry
from arm_games_common.hand_camera import (RESOLUTION, camera_from_tcp, close_views, lean, overview, spot_under,
                                          tcp_for_camera)

from .pick_place import NO_REACH, NOTHING, SkillResult, pick_at, place_at

ALREADY_HOLDING, NOT_HOLDING = "already holding something", "not holding anything"
UNKNOWN_SQUARE, UNKNOWN_PIECE, HOME = "unknown square", "unknown piece", "home"
TRAY_FULL, LOOKING = "the tray is full", "looking"
LOOK_FIRST, NOT_ON_BOARD = "look first, there is no picture to point in", "that point is not on the board"
TRAY_SLOTS = 16
OPEN_MARGIN = 0.016             # finger opening beyond the gripped part, both sides together
RELEASE_GAP = 0.001             # let go just above the surface
FULLY_OPEN = 0.05


class ChessSkills:
    SKILLS = ("home", "look_at", "pick", "place", "discard", "take_spare_queen", "reset")

    def __init__(self, motion, geom: BoardGeometry, *, safe_height: float, grasp_yaw_deg: float = 0.0):
        self._motion, self._geom = motion, geom
        self._safe_z = geom.board_z + safe_height
        self._yaw = math.radians(grasp_yaw_deg)
        self._discarded = 0
        self.holding: str | None = None
        self._picture = None                    # the camera's pose when the hand last stopped to look

    def home(self) -> SkillResult:
        return SkillResult(True, HOME) if self._motion.move_to_named("ready") else SkillResult(False, NO_REACH)

    def look_at(self, where: str) -> SkillResult:
        """Hold the hand camera over the whole board ("board") or close to one square."""
        try:
            cameras = [overview(self._geom)] if where == "board" else close_views(self._geom, where)
        except (ValueError, TypeError):
            return SkillResult(False, UNKNOWN_SQUARE)
        self._picture = None
        reached = any(self._motion.move_to_pose(*tcp_for_camera(camera)) for camera in cameras)
        if not reached:
            return SkillResult(False, NO_REACH)
        self._picture = camera_from_tcp(*self._motion.tcp_pose())       # where it really is, from the joints
        if where == "board":
            return SkillResult(True, LOOKING)
        return SkillResult(True, f"{LOOKING}, heads lean to the {lean(self._picture, self._geom, where)}")

    def pick(self, column: float, row: float, piece: str) -> SkillResult:
        """Pick up the piece whose foot is at this pixel of the latest picture."""
        if self.holding:
            return SkillResult(False, ALREADY_HOLDING)
        if piece not in PIECE_LETTER:
            return SkillResult(False, UNKNOWN_PIECE)
        if self._picture is None:
            return SkillResult(False, LOOK_FIRST)
        spot = self._spot_at(column, row)
        square = self._geom.square_at(*spot) if spot is not None else None
        if square is None:
            return SkillResult(False, NOT_ON_BOARD)
        result = self._pick((*spot, self._geom.board_z), PIECE_LETTER[piece])
        if result.ok:
            return SkillResult(True, f"{result.message}, from {square}")
        if result.message == NOTHING:
            return SkillResult(False, f"{NOTHING}, reached down on {square}")
        return result

    def place(self, square: str) -> SkillResult:
        if not self.holding:
            return SkillResult(False, NOT_HOLDING)
        try:
            spot = self._geom.square_center(square)
        except (ValueError, TypeError):
            return SkillResult(False, UNKNOWN_SQUARE)
        return self._place(spot)

    def discard(self) -> SkillResult:
        if not self.holding:
            return SkillResult(False, NOT_HOLDING)
        if self._discarded >= TRAY_SLOTS:
            return SkillResult(False, TRAY_FULL)
        result = self._place(self._geom.tray_slot(self._discarded))
        if result.ok:
            self._discarded += 1
        return result

    def take_spare_queen(self) -> SkillResult:
        if self.holding:
            return SkillResult(False, ALREADY_HOLDING)
        return self._pick(self._geom.spare_queen, "q")

    def reset(self, new_game: bool = False) -> SkillResult:
        """After the pieces were put back for us: an empty hand, and an empty tray for a new game."""
        self._motion.set_gripper(FULLY_OPEN)
        self.holding = None
        if new_game:
            self._discarded = 0
        return self.home()

    def _spot_at(self, column, row) -> tuple[float, float] | None:
        for value in (column, row):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < RESOLUTION:
                return None
        return spot_under(self._picture, column, row, self._geom.board_z)

    def _opening(self, letter: str) -> float:
        return self._geom.grip_width(letter) + OPEN_MARGIN

    def _pick(self, spot, letter: str) -> SkillResult:
        x, y, z = spot
        result = pick_at(self._motion, (x, y, z + self._geom.grip_height(letter)),
                         open_to=self._opening(letter), safe_z=self._safe_z, yaw=self._yaw)
        if result.ok:
            self.holding = letter
        return result

    def _place(self, spot) -> SkillResult:
        x, y, z = spot
        result = place_at(self._motion, (x, y, z + self._geom.grip_height(self.holding) + RELEASE_GAP),
                          open_to=self._opening(self.holding), safe_z=self._safe_z, yaw=self._yaw)
        if result.ok:
            self.holding = None
        return result
