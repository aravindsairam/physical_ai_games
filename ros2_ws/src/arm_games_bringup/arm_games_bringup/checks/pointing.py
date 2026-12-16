"""Pointing at pieces for the checks, with perfect eyes and a chosen amount of error."""
import math

from arm_games_common.hand_camera import camera_from_tcp, project


class Pointer:
    def __init__(self, motion, skills, geom):
        self._motion, self._skills, self._geom = motion, skills, geom

    def pick(self, piece: dict, name: str, *, error_m: float = 0.0, direction: float = 0.0):
        """Lean in on the piece, point error_m away from its foot, and pick it up."""
        x, y = piece["xyz"][:2]
        looked = self._skills.run("look_at", where=self._geom.square_at(x, y))
        if not looked.ok:
            return looked
        camera = camera_from_tcp(*self._motion.tcp_pose())
        spot = (x + error_m * math.cos(direction), y + error_m * math.sin(direction), self._geom.board_z)
        column, row = project(camera, [spot])[0]
        return self._skills.run("pick", column=float(column), row=float(row), piece=name)
