import re

import cv2
import numpy as np
import pytest
from arm_games_agent.cube_backend import NO_IMAGE
from arm_games_agent.cube_solver import format_turns, solve_facelets
from arm_games_agent.cube_tools import (ACCEPTED, HELP_REPLY, NOT_SOLVED, NOT_VALID, OWNER_RESET_REPLY, STOPPED_REPLY,
                                        build_cube_tools)
from arm_games_common.cube_model import SOLVED, turn
from arm_games_skills.pick_place import SkillResult
from cube_fakes import make_backend
from cube_readings import READING, STATE


@pytest.mark.parametrize("where, camera, above", [
    ("left", "left_hand", "right"), ("right", "right_hand", "left"),
    ("front", "left_hand", "left"), ("back", "right_hand", "right")])
def test_look_moves_that_hand_and_takes_one_picture(where, camera, above):
    b, f = make_backend()
    out = b.look(where)
    assert f.skills.calls == [("look_at", {"where": where})] and f.camera.grabbed == [camera]
    assert out.text == f"the {where} face; above it in the picture is the {above} face" and len(out.images_png) == 1
    assert cv2.imdecode(np.frombuffer(out.images_png[0], np.uint8), cv2.IMREAD_COLOR).shape == (1024, 1024, 3)


def test_look_without_a_picture_is_an_error():
    b, f = make_backend()
    f.camera.dead = {"left_hand"}
    out = b.look("left")
    assert out.is_error and out.images_png == [] and out.text == NO_IMAGE


def test_look_that_cannot_be_reached_takes_no_picture():
    b, f = make_backend()
    f.skills.next_result = SkillResult(False, "arm could not reach")
    out = b.look("front")
    assert out.is_error and out.text == "arm could not reach" and f.camera.grabbed == []


def test_solve_cube_returns_turns_and_shows_the_reading():
    b, f = make_backend()
    out = b.solve_cube(READING)
    assert out.text == "turns: " + format_turns(solve_facelets(STATE)) and not out.ends_turn
    assert f.events.emitted[-1] == {"kind": "cube", "facelets": STATE}


@pytest.mark.parametrize("faces", ["abc", None, [], [{"centre": "white"}] * 6])
def test_a_reading_that_is_no_cube_gets_the_fixed_reply(faces):
    b, f = make_backend()
    assert b.solve_cube(faces).text == NOT_VALID and f.events.emitted == []


def test_turns_are_counted_and_followed_on_the_page_from_claudes_reading():
    b, f = make_backend(facelets=SOLVED)                        # what is really there does not matter for this
    b.turn_face("red", "cw")
    assert b.turns == 1 and "cube" not in f.events.kinds()      # nothing read yet, so nothing to show
    b.solve_cube(READING)
    b.turn_face("red", "cw")
    assert f.events.emitted[-1] == {"kind": "cube", "facelets": turn(STATE, "R")}
    f.skills.next_result = SkillResult(False, "nothing in the gripper")
    out = b.turn_face("red", "cw")
    assert out.is_error and out.text == "nothing in the gripper" and b.turns == 2


def test_rolls_and_words_go_to_the_robot():
    b, f = make_backend()
    b.roll_cube("left", "half")
    b.tell_robot("white", "red")
    assert f.skills.calls == [("roll_cube", {"arm": "left", "direction": "half"}),
                              ("know_cube", {"left": "white", "right": "red"})]


def test_fetch_cube():
    b, f = make_backend()
    assert b.fetch_cube().text == "done" and f.skills.calls == [("fetch_cube", {})]


def test_declare_solved():
    b, f = make_backend(facelets=STATE)
    out = b.declare_solved()
    assert out.text == NOT_SOLVED and not out.ends_turn and not b.solved
    f.world.facelets = SOLVED
    out = b.declare_solved()
    assert out.text == ACCEPTED and out.ends_turn and b.solved


def test_declare_solved_on_stale_state_is_not_solved():
    b, f = make_backend(facelets=SOLVED)
    f.world.stale = True
    assert b.declare_solved().text == NOT_SOLVED


def test_ask_for_help_puts_the_cube_back_and_counts():
    b, f = make_backend()
    assert b.ask_for_help("dropped it").text == HELP_REPLY
    assert f.world.sent == [("reset_cube", {})] and f.skills.calls == [("reset", {})] and b.interventions == 1
    assert f.events.emitted[-1] == {"kind": "reset", "total": 1}


def test_owner_reset_replaces_the_next_action_once():
    b, f = make_backend()
    f.interrupt.reset = True
    assert b.turn_face("red", "cw").text == OWNER_RESET_REPLY
    assert f.skills.calls == [("reset", {})] and b.interventions == 1 and not f.interrupt.reset
    assert b.turn_face("red", "cw").text == "done"


def test_owner_quit_ends_the_conversation():
    b, f = make_backend()
    f.interrupt.quit = True
    out = b.look("left")
    assert out.text == STOPPED_REPLY and out.ends_turn and f.skills.calls == []


def test_no_reply_reveals_the_stickers():
    """Whatever Claude does, the only words about colours are its own, worked through the solver or the robot."""
    b, f = make_backend(facelets=STATE)
    replies = [b.look("left").text, b.solve_cube("x").text, b.declare_solved().text, b.ask_for_help("x").text, b.say("hi").text]
    assert not [r for r in replies if re.search("white|red|green|yellow|orange|blue", r)]


def test_tools():
    tools = {t.name: t for t in build_cube_tools(make_backend()[0])}
    assert list(tools) == ["look", "fetch_cube", "roll_cube", "solve_cube", "tell_robot", "turn_face", "declare_solved", "say",
                           "ask_for_help"]
    assert all(t.input_schema["additionalProperties"] is False for t in tools.values())
    assert tools["turn_face"].handler({"colour": "red", "direction": "cw"}).text == "done"
    for bad in ({"colour": "red"}, {"colour": "red", "direction": "cw", "x": 1}):
        assert tools["turn_face"].handler(bad).is_error
