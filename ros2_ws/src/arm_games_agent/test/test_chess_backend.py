import re

import pytest
from fake_claude import PNG
from fakes import G, FakeCamera, FakeEvents, FakeInterrupt, FakeSkills, FakeWorld

from arm_games_agent.chess_backend import RealChessBackend
from arm_games_agent.chess_referee import ChessReferee
from arm_games_agent.chess_tools import RESET_REPLY
from arm_games_skills.pick_place import SkillResult


class Parts:
    pass


def make_backend(camera=None, skills=None, world=None, white="e4"):
    f = Parts()
    f.referee, f.skills, f.camera = ChessReferee(), skills or FakeSkills(), camera or FakeCamera()
    f.world, f.events, f.interrupt = world or FakeWorld(), FakeEvents(), FakeInterrupt()
    if white:
        f.referee.push_white(white)
    backend = RealChessBackend(referee=f.referee, skills=f.skills, camera=f.camera, world=f.world, geom=G,
                               events=f.events, interrupt=f.interrupt)
    backend.start_turn()
    return backend, f


def test_look_points_the_hand_and_then_takes_the_picture():
    b, f = make_backend()
    out = b.look("board")
    assert f.skills.calls == [("look_at", {"where": "board"})] and f.camera.grabbed == ["hand"]
    assert out.text == "the whole board" and out.images_png == [PNG] and not out.is_error


def test_look_at_a_square():
    b, f = make_backend(skills=FakeSkills([SkillResult(True, "looking, heads lean to the bottom")]))
    assert b.look("e4").text == "close view of e4, heads lean to the bottom"
    assert f.skills.calls == [("look_at", {"where": "e4"})]


def test_look_that_cannot_reach_or_makes_no_sense_takes_no_picture():
    for message in ("unknown square", "arm could not reach"):
        b, f = make_backend(skills=FakeSkills([SkillResult(False, message)]))
        out = b.look("z9")
        assert out.is_error and out.text == message and out.images_png == [] and f.camera.grabbed == []


def test_look_camera_timeout_is_an_error_without_image():
    b, _ = make_backend(camera=FakeCamera(timeout=True))
    out = b.look("board")
    assert out.is_error and out.images_png == [] and out.text == "camera did not return an image"


def test_third_wrong_report_reveals_the_move():
    b, f = make_backend()
    replies = [b.report_opponent_move("d4").text for _ in range(3)]
    assert replies == ["incorrect", "incorrect", "incorrect, white played e4"]
    assert b.misreads == 1 and "misread" in f.events.kinds()


def test_wrong_reports_are_counted_per_turn():
    b, _ = make_backend()
    b.report_opponent_move("d4"), b.report_opponent_move("d4")
    b.start_turn()
    assert b.report_opponent_move("d4").text == "incorrect"
    assert b.report_opponent_move("e2e4").text == "correct"


def test_end_turn_before_announce():
    b, _ = make_backend()
    out = b.end_turn()
    assert out.text == "announce your move first" and not out.ends_turn


def test_end_turn_accepted_ends_the_turn():
    b, f = make_backend()
    assert b.announce_move("e5").text == "legal"
    f.world.squares = f.referee.expected_after_pending()
    out = b.end_turn()
    assert out.text == "accepted" and out.ends_turn and f.referee.score_sheet() == "1. e4 e5"


def test_end_turn_mismatch_does_not_end():
    b, f = make_backend()
    b.announce_move("e5")
    f.world.squares = {"e5": "p"}
    out = b.end_turn()
    assert out.text == "board does not match your move" and not out.ends_turn
    assert f.referee.score_sheet() == "1. e4"


def test_end_turn_with_stale_world_state_is_a_mismatch():
    b, _ = make_backend(world=FakeWorld(stale=True))
    b.announce_move("e5")
    assert b.end_turn().text == "board does not match your move"


def test_skills_are_run_with_their_arguments():
    b, f = make_backend()
    b.pick(510, 730, "pawn"), b.place("e5"), b.discard(), b.take_spare_queen()
    assert f.skills.calls == [("pick", {"column": 510, "row": 730, "piece": "pawn"}), ("place", {"square": "e5"}),
                              ("discard", {}), ("take_spare_queen", {})]


def test_failed_skill_is_an_error_result():
    b, _ = make_backend(skills=FakeSkills([SkillResult(False, "nothing in the gripper")]))
    out = b.pick(510, 730, "pawn")
    assert out.is_error and out.text == "nothing in the gripper" and not out.ends_turn


def test_notes_and_speech():
    b, f = make_backend()
    assert b.save_note("castle soon").text == "saved" and b.notes == ["castle soon"]
    assert b.say("hello").text == "ok"
    assert f.events.emitted[-1] == {"kind": "say", "text": "hello"}


def test_call_arbiter_requests_reset_and_ends():
    b, _ = make_backend()
    out = b.call_arbiter("a pawn fell over")
    assert out.text == RESET_REPLY and out.ends_turn and b.reset_requested
    b.start_turn()
    assert not b.reset_requested


def test_resign():
    b, _ = make_backend()
    out = b.resign()
    assert out.text == "ok" and out.ends_turn and b.resigned


def test_owner_reset_interrupts_any_tool():
    b, f = make_backend()
    f.interrupt.reset = True
    out = b.pick(510, 730, "pawn")
    assert out.text == RESET_REPLY and out.ends_turn and b.reset_requested and f.skills.calls == []


@pytest.mark.parametrize("skill_message", ["holding something, from e7", "nothing in the gripper, reached down on e7", "arm could not reach",
                                            "the tray is full", "that point is not on the board"])
def test_every_reply_is_from_the_allowed_set(skill_message):
    allowed = {"the whole board", "close view of e4, heads lean to the top", "camera did not return an image", "correct", "incorrect",
               "legal", "illegal", "announce your move first", "board does not match your move", "accepted", "saved",
               "ok", RESET_REPLY, skill_message, "done"}
    b, f = make_backend(skills=FakeSkills([SkillResult(True, "looking"), SkillResult(True, "looking, heads lean to the top")] + [SkillResult(False, skill_message)] * 4))
    outs = [b.end_turn(), b.look("board"), b.look("e4"), b.announce_move("Ke5"),
            b.announce_move("e5"), b.end_turn(), b.pick(510, 730, "pawn"), b.place("e5"), b.discard(),
            b.take_spare_queen(), b.save_note("n"), b.say("s"), b.report_opponent_move("e4")]
    outs += [b.report_opponent_move("a3") for _ in range(4)] + [b.call_arbiter("r"), b.resign()]
    for out in outs:
        assert out.text in allowed or re.match(r"^incorrect, white played \S+$", out.text), out.text


def test_ambiguous_report_does_not_count_as_wrong():
    b, f = make_backend(white=None)
    f.referee.__init__("4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1")
    f.referee.push_white("Nbd2")
    assert [b.report_opponent_move("Nd2").text for _ in range(4)] == ["ambiguous, name the square it came from"] * 4
    assert b.misreads == 0 and b.report_opponent_move("Nbd2").text == "correct"
