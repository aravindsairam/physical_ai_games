class FakeMotion:
    """Records calls; same methods as MotionClient."""

    def __init__(self, close_opening: float = 0.02, fail_on_move: int | None = None):
        self.close_opening = close_opening
        self.fail_on_move = fail_on_move
        self.fail_moves = set()
        self.arm_error = 0.0
        self.calls = []
        self.quats = []
        self._moves = 0

    def move_to_pose(self, xyz, quat_xyzw, *, linear: bool = False, speed: float = 0.5) -> bool:
        self._moves += 1
        self.calls.append(("move", tuple(xyz), linear))
        self.quats.append(quat_xyzw)
        return self._moves != self.fail_on_move and self._moves not in self.fail_moves

    def tcp_pose(self):
        """Where the last move went, give or take what a real arm is off by."""
        x, y, z = self.calls[-1][1]
        return (x + self.arm_error, y, z), self.quats[-1]

    def move_to_named(self, name: str, *, speed: float = 0.5) -> bool:
        self.calls.append(("named", name))
        return True

    def set_gripper(self, opening_m: float) -> float:
        self.calls.append(("grip", opening_m))
        return self.close_opening if opening_m == 0.0 else opening_m
