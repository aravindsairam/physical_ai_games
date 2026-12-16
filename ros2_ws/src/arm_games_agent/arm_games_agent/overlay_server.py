"""The local web page: live cameras, the board the owner plays on, and what Claude sees, thinks and does.

The chess program serves it with a game to play. Started on its own it replays a finished run.

Every request is answered and closed at once. Nothing is streamed, because a browser
opens at most six connections to one site over all its tabs: with a few tabs open,
streams use them up and the board stops answering.
"""
import argparse
import json
import re
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PAGE = Path(__file__).with_name("overlay.html")
FRAME = re.compile(r"^/frames/([0-9]+_[a-z_]+\.png)$")
MAX_REQUEST = 1000


def newest_run(recordings: Path) -> Path | None:
    """The run folder whose name, which ends in its start time, is the latest."""
    runs = [log.parent for log in Path(recordings).glob("*/events.jsonl")]
    return max(runs, key=lambda run: run.name.split("-", 1)[-1], default=None)


def read_events(run: Path, after: int) -> list[dict]:
    """The run's events from number `after` on. A line still being written is left for later."""
    try:
        lines = (run / "events.jsonl").read_text(encoding="utf-8").split("\n")[:-1]
    except FileNotFoundError:
        return []
    return [json.loads(line) for line in lines[after:]]


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, find_run, view, live, **kwargs):
        self._find_run, self._view, self._live = find_run, view, live
        super().__init__(*args, **kwargs)

    def do_GET(self):
        url = urlsplit(self.path)
        query = {name: values[-1] for name, values in parse_qs(url.query).items()}
        run, frame = self._find_run(), FRAME.match(url.path)
        if url.path == "/":
            self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/poll":
            self.server.page_seen = True
            self._poll(run, query)
        elif frame and run and (run / "frames" / frame[1]).is_file():
            self._send((run / "frames" / frame[1]).read_bytes(), "image/png")
        elif url.path.startswith("/live/") and self._live is not None and url.path[6:] in self._live:
            self._live_picture(url.path[6:], _count(query.get("after")))
        else:
            self.send_error(404)

    def do_POST(self):
        """The owner's clicks. A move costs money, so only this page itself may send one."""
        if self.path != "/act":
            self.send_error(404)
            return
        here = {f"{name}:{self.server.server_address[1]}" for name in ("localhost", "127.0.0.1")}
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") not in here or self.headers.get("Content-Type") != "application/json"
                or (origin is not None and origin.removeprefix("http://") not in here)):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= MAX_REQUEST:
                raise ValueError("bad length")
            request = json.loads(self.rfile.read(length))
        except ValueError:
            self.send_error(400)
            return
        if self._view is not None and self._view.act(request):
            self._send(b"{}", "application/json")
        else:
            self.send_error(409)

    def _poll(self, run: Path | None, query: dict) -> None:
        """The game as it is now, and every event since the page last asked."""
        after = _count(query.get("after")) if run is not None and query.get("run") == run.name else 0
        events = read_events(run, after) if run is not None else []
        self._send(json.dumps({"run": run.name if run is not None else None, "events": events,
                               "next": after + len(events),
                               "state": self._view.state() if self._view else {}}).encode(), "application/json")

    def _live_picture(self, name: str, after: int) -> None:
        picture = self._live.next_frame(name, after)
        if picture is None:
            self.send_response(204)
            self.end_headers()
        else:
            self._send(picture[1], "image/jpeg", {"X-Frame": str(picture[0])})

    def _send(self, body: bytes, kind: str, headers: dict | None = None) -> None:
        self.send_response(200)
        for name, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                            **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


def _count(text: str | None) -> int:
    return int(text) if text is not None and text.isdecimal() else 0


def serve(directory: Path, port: int = 8765, *, find_run=None, view=None, live=None) -> ThreadingHTTPServer:
    """A server for one run's folder, or for whatever find_run() returns at the time.

    view (state(), act(request)) and live (a LiveCamera) make it a page to play on.
    """
    handler = partial(Handler, find_run=find_run or (lambda: Path(directory)), view=view, live=live)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    server.page_seen = False                    # True once a browser has the page open
    return server


def main():
    from arm_games_common.config import repo_root

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", type=Path, help="a run's folder; default: always the newest run")
    parser.add_argument("--port", type=int, default=8765)
    args, _ = parser.parse_known_args()
    recordings = repo_root() / "recordings"
    server = serve(args.dir, args.port, find_run=None if args.dir else lambda: newest_run(recordings))
    print(f"overlay at http://localhost:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
