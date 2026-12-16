"""Deciding that joints have stopped, from positions (reported velocities are noisy at rest)."""


class StillnessDetector:
    """True once no joint has left a small band around where it was for hold_s."""

    def __init__(self, tolerance: float, hold_s: float):
        self._tolerance, self._hold_s = tolerance, hold_s
        self._anchor = None
        self._since = 0.0

    def update(self, now_s: float, positions) -> bool:
        moved = self._anchor is None or any(
            abs(p - a) > self._tolerance for p, a in zip(positions, self._anchor))
        if moved:
            self._anchor, self._since = list(positions), now_s
        return now_s - self._since >= self._hold_s
