import json

from arm_games_agent.events import EventLog


def test_emit_appends_one_json_line_each(tmp_path):
    log = EventLog(tmp_path / "game")
    log.emit("say", text="hello")
    log.emit("reset")
    lines = [json.loads(l) for l in (tmp_path / "game" / "events.jsonl").read_text().splitlines()]
    assert [(l["kind"], l.get("text")) for l in lines] == [("say", "hello"), ("reset", None)]
    assert lines[0]["t"] <= lines[1]["t"]


def test_save_image_numbers_files(tmp_path):
    log = EventLog(tmp_path)
    assert log.save_image(b"a", "top") == "frames/0001_top.png"
    assert log.save_image(b"b", "angled") == "frames/0002_angled.png"
    assert (tmp_path / "frames" / "0002_angled.png").read_bytes() == b"b"


def test_listener_hears_every_event_after_it_is_written(tmp_path):
    heard = []
    log = EventLog(tmp_path, listener=lambda e: heard.append(
        (e["kind"], len((tmp_path / "events.jsonl").read_text().splitlines()))))
    log.emit("a"), log.emit("b")
    assert heard == [("a", 1), ("b", 2)]
