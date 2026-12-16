import json
import threading
import urllib.error
import urllib.request

import pytest

from arm_games_agent.events import EventLog
from arm_games_agent.overlay_server import newest_run, serve


@pytest.fixture
def running(tmp_path):
    log = EventLog(tmp_path)
    server = serve(tmp_path, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield log, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def poll(url, **query):
    query = "&".join(f"{k}={v}" for k, v in query.items())
    return json.load(urllib.request.urlopen(f"{url}/poll?{query}", timeout=2))


def test_poll_gives_the_events_the_page_has_not_seen(running):
    log, url = running
    old = [log.emit("say", text="one"), log.emit("say", text="two")]
    first = poll(url)
    assert first["events"] == old and first["next"] == 2 and first["run"] == log.directory.name
    assert poll(url, run=first["run"], after=2)["events"] == []
    new = log.emit("say", text="three")
    assert poll(url, run=first["run"], after=2)["events"] == [new]


def test_poll_starts_over_for_a_new_run_and_on_nonsense(running):
    log, url = running
    event = log.emit("say", text="one")
    for query in ({"run": "an-older-game", "after": 7}, {"run": log.directory.name, "after": "x"},
                  {"run": log.directory.name, "after": -3}):
        assert poll(url, **query)["events"] == [event]


def test_a_half_written_line_is_left_for_later(running):
    log, url = running
    event = log.emit("say", text="one")
    with open(log.directory / "events.jsonl", "a") as f:
        f.write('{"t": 1, "ki')
    assert poll(url)["events"] == [event] and poll(url)["next"] == 1


def test_poll_before_any_run(tmp_path):
    server = serve(None, port=0, find_run=lambda: None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert poll(f"http://127.0.0.1:{server.server_address[1]}") == {"run": None, "events": [], "next": 0, "state": {}}
    finally:
        server.shutdown()


def test_page_and_frames(running):
    log, url = running
    name = log.save_image(b"png bytes", "top")
    assert urllib.request.urlopen(f"{url}/{name}", timeout=2).read() == b"png bytes"
    assert b"What Claude sees" in urllib.request.urlopen(url + "/", timeout=2).read()


@pytest.mark.parametrize("path", ["/frames/../events.jsonl", "/frames/%2e%2e/events.jsonl", "/frames/none.png",
                                  "/events.jsonl", "/frames/"])
def test_nothing_else_is_served(running, path):
    log, url = running
    log.emit("say", text="x")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(url + path, timeout=2)
    assert error.value.code == 404


def test_newest_run(tmp_path):
    assert newest_run(tmp_path) is None
    for name in ("chess-20260101-100000", "chess-20260102-100000", "checks"):
        (tmp_path / name).mkdir()
    for name in ("chess-20260101-100000", "chess-20260102-100000"):
        (tmp_path / name / "events.jsonl").touch()
    assert newest_run(tmp_path).name == "chess-20260102-100000"


class FakeLive:
    def __contains__(self, name):
        return name == "scene"

    def next_frame(self, name, after):
        return (after + 1, b"jpeg-%d" % (after + 1)) if after < 2 else None


class FakeGame:
    """What the chess program gives the page: state, actions and live cameras."""
    def __init__(self):
        self.requests = []

    def state(self):
        return {"fen": "x", "asking": "move"}

    def act(self, request):
        self.requests.append(request)
        return request == {"do": "reset"}


@pytest.fixture
def playing(tmp_path):
    EventLog(tmp_path)
    game = FakeGame()
    live = FakeLive()
    server = serve(tmp_path, port=0, view=game, live=live)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Playing(game, f"http://127.0.0.1:{server.server_address[1]}", server)
    server.shutdown()


class Playing(tuple):
    def __new__(cls, game, url, server):
        self = super().__new__(cls, (game, url))
        self.server = server
        return self


def post(url, body, **headers):
    request = urllib.request.Request(url + "/act", data=body, method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    try:
        return urllib.request.urlopen(request, timeout=2).status
    except urllib.error.HTTPError as error:
        return error.code


def test_state_and_actions(playing):
    game, url = playing
    assert poll(url)["state"] == {"fen": "x", "asking": "move"}
    assert post(url, b'{"do": "reset"}') == 200
    assert post(url, b'{"do": "retry"}') == 409            # understood, but not possible now
    assert game.requests == [{"do": "reset"}, {"do": "retry"}]


def test_other_websites_cannot_play_for_the_owner(playing):
    """A move costs money, so a page from elsewhere must not be able to post one."""
    game, url = playing
    assert post(url, b'{"do": "reset"}', Origin="https://evil.example") == 403
    assert post(url, b'{"do": "reset"}', Host="evil.example") == 403
    assert post(url, b'{"do": "reset"}', **{"Content-Type": "text/plain"}) == 403
    assert post(url, b"not json") == 400 and post(url, b"x" * 5000) == 400
    assert game.requests == []
    assert post(url, b'{"do": "reset"}', Origin=url) == 200


def test_live_pictures_come_one_at_a_time(playing):
    """No request may stay open: a browser allows only six per site, over all its tabs."""
    _, url = playing
    reply = urllib.request.urlopen(url + "/live/scene?after=0", timeout=2)
    assert reply.headers["Content-Type"] == "image/jpeg" and reply.headers["X-Frame"] == "1" and reply.read() == b"jpeg-1"
    assert urllib.request.urlopen(url + "/live/scene?after=1", timeout=2).read() == b"jpeg-2"
    assert urllib.request.urlopen(url + "/live/scene?after=2", timeout=2).status == 204      # nothing new
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(url + "/live/nothing", timeout=2)


def test_the_server_knows_whether_a_page_is_open(playing):
    _, url = playing
    server = playing.server
    assert server.page_seen is False
    poll(url)
    assert server.page_seen is True


def test_a_replay_has_no_game_to_play(running):
    _, url = running
    assert poll(url)["state"] == {}
    assert post(url, b'{"do": "reset"}') == 409
