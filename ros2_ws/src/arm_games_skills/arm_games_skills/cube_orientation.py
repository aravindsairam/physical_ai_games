"""Which colour faces which way, followed through the robot's own moves.

It starts from what Claude says it sees. Nothing here comes from the simulator.
"""
from dataclasses import dataclass

from arm_games_common.cube_model import COLOUR_OF_FACE, FACE_NORMAL, FACE_OF_COLOUR

OPPOSITE = {"left": "below_right", "right": "below_left", "front": "back"}
OPPOSITE.update({b: a for a, b in list(OPPOSITE.items())})
SIDES = ("left", "right", "front", "back", "below_left", "below_right")
# The four sides around each arm's face, clockwise for someone looking at that face.
AROUND = {"left": ("right", "front", "below_left", "back"), "right": ("left", "back", "below_right", "front")}


def _cross(a, b) -> tuple[int, int, int]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


_FACE_AT = {normal: face for face, normal in FACE_NORMAL.items()}


@dataclass(frozen=True)
class Orientation:
    colours: tuple[str, ...]                    # in the order of SIDES

    @classmethod
    def from_colours(cls, left: str, right: str) -> "Orientation":
        """Two neighbouring centre colours fix how a cube lies, as all cubes have the same colour scheme."""
        if left not in FACE_OF_COLOUR or right not in FACE_OF_COLOUR:
            raise ValueError("unknown colour")
        l, r = FACE_NORMAL[FACE_OF_COLOUR[left]], FACE_NORMAL[FACE_OF_COLOUR[right]]
        back = _cross(l, r)
        if not any(back):
            raise ValueError(f"{left} and {right} are not neighbours")
        out = {"left": l, "right": r, "back": back}
        out.update({OPPOSITE[side]: tuple(-v for v in n) for side, n in list(out.items())})
        return cls(tuple(COLOUR_OF_FACE[_FACE_AT[out[side]]] for side in SIDES))

    def colour_at(self, side: str) -> str:
        return self.colours[SIDES.index(side)]

    def side_of(self, colour: str) -> str:
        return SIDES[self.colours.index(colour)]

    def after_regrip(self, arm: str, quarter: int) -> "Orientation":
        ring, now = AROUND[arm], dict(zip(SIDES, self.colours))
        moved = {ring[(i + quarter) % 4]: now[side] for i, side in enumerate(ring)}
        return Orientation(tuple({**now, **moved}[side] for side in SIDES))

    def plan(self, colour: str) -> tuple[list[tuple[str, int]], str]:
        """The regrips that bring a colour up to one of the arms, and which arm's side it is then on."""
        side = self.side_of(colour)
        if side in AROUND:
            return [], side
        for quarter in (1, -1, 2):
            for arm, other in (("left", "right"), ("right", "left")):
                if self.after_regrip(arm, quarter).side_of(colour) == other:
                    return [(arm, quarter)], other
        raise AssertionError("every face is one regrip away")
