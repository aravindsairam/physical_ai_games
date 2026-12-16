"""The cube run as the web page shows it, and the page's buttons as answers to it."""
SCRAMBLES = (3, 8, 20)          # random turns the owner can choose from


class CubeView:
    def __init__(self, console):
        self._console = console
        self.outcome: str | None = None

    def refresh(self, _event=None) -> None:
        """Nothing to keep: the page follows the run's events."""

    def state(self) -> dict:
        return {"game": "cube", "asking": self._console.asking, "outcome": self.outcome, "scrambles": list(SCRAMBLES)}

    def act(self, request) -> bool:
        do = request.get("do") if isinstance(request, dict) else None
        if do == "scramble":
            turns = request.get("turns")
            return type(turns) is int and turns in SCRAMBLES and self._console.offer(str(turns), to="scramble")
        if do in ("reset", "quit"):
            return self._console.offer(do)
        if do in ("retry", "new"):
            return self._console.offer(do, to=do)
        return False
