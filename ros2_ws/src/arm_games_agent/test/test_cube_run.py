from types import SimpleNamespace

from arm_games_agent.claude_loop import TurnResult
from arm_games_agent.cube_prompt import CUBE_SYSTEM_PROMPT, build_start_message
from arm_games_agent.cube_run import CubeRun
from arm_games_common.cube_model import SOLVED
from cube_fakes import make_backend
from cube_readings import STATE


def make_run(lines=(), conversations=()):
    backend, f = make_backend(facelets=STATE)
    f.lines, f.said, f.messages = list(lines), [], []
    waiting = list(conversations)

    def make_loop():
        talk = waiting.pop(0)

        def run_turn(message):
            f.messages.append(message)
            assert f.interrupt.active
            return talk(backend, f)
        return SimpleNamespace(run_turn=run_turn)

    run = CubeRun(backend=backend, world=f.world, skills=f.skills, events=f.events, interrupt=f.interrupt,
                  make_loop=make_loop, read_line=lambda prompt: f.lines.pop(0), write=f.said.append)
    return run, f


def solves(backend, f):
    f.world.facelets = SOLVED
    backend.declare_solved()
    return TurnResult("ended", 1)


def stops(status):
    return lambda backend, f: TurnResult(status, 5, "why")


def owner_quits(backend, f):
    f.interrupt.quit = True
    backend.look("left")
    return TurnResult("ended", 1)


def test_solved_run():
    run, f = make_run(conversations=[solves])
    assert run.run(STATE) == "solved"
    assert f.world.sent == [("set_cube", {"facelets": STATE, "on_table": True})] and f.skills.calls[0] == ("reset", {})
    assert f.events.emitted[-1]["kind"] == "game_over" and not f.interrupt.active
    assert f.skills.calls[-1] == ("home", {})


def test_the_start_message_cannot_carry_the_scramble():
    run, f = make_run(conversations=[solves])
    run.run(STATE)
    assert f.messages == [build_start_message()] and [c["type"] for c in f.messages[0]] == ["text"]


def test_a_stop_pauses_and_retry_keeps_the_cube():
    run, f = make_run(lines=["hm", "retry"], conversations=[stops("api_error"), solves])
    assert run.run(STATE) == "solved"
    assert [s for s in f.world.sent if s[0] == "set_cube"] == [("set_cube", {"facelets": STATE, "on_table": True})]
    assert {"kind": "paused", "status": "api_error", "detail": "why"} in f.events.emitted


def test_cap_reached_then_quit():
    run, f = make_run(lines=["quit"], conversations=[stops("cap_reached")])
    assert run.run(STATE) == "quit"


def test_owner_quits_while_claude_works():
    run, f = make_run(conversations=[owner_quits])
    assert run.run(STATE) == "quit"


def test_a_stop_between_calls_ends_the_run():
    def stopped(backend, f):
        f.interrupt.quit = True
        return TurnResult("interrupted", 2)
    run, f = make_run(conversations=[stopped])
    assert run.run(STATE) == "quit"


def test_prompt_names_every_tool_side_and_colour():
    for word in ["look", "fetch_cube", "roll_cube", "solve_cube", "tell_robot", "turn_face", "declare_solved", "ask_for_help", "say",
                 "white", "red", "green", "yellow", "orange", "blue", "left", "right", "front", "back", "clockwise"]:
        assert word in CUBE_SYSTEM_PROMPT.lower()
