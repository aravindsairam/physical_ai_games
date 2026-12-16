import pytest
from arm_games_agent.cube_solver import faces_to_facelets
from arm_games_agent.cube_tools import NOT_VALID
from arm_games_agent.eval_cube_perception import ReplayBackend, case_passes, eval_tools, wrong_stickers
from arm_games_common.cube_model import SOLVED
from cube_fakes import make_backend
from cube_readings import READING, STATE, solved_reading


def test_case_passes():
    assert case_passes([(True, True)])
    assert case_passes([(False, False), (True, True)])
    assert not case_passes([(True, False), (True, True)])       # a valid but wrong reading would have sent wrong turns
    assert not case_passes([(False, False), (False, False)])
    assert not case_passes([])


@pytest.fixture
def replay(tmp_path):
    for right in (0, 1):
        for left in (0, 1):
            for where in ("left", "right", "front", "back"):
                (tmp_path / f"r{right}l{left}_{where}.png").write_bytes(f"{right}{left}{where}".encode())
    return ReplayBackend(tmp_path, STATE)


def seen(backend, where):
    return backend.look(where).images_png[0].decode()


def test_pictures_follow_the_rolls(replay):
    assert seen(replay, "left") == "00left"
    replay.roll_cube("right", "half")
    assert seen(replay, "left") == "10left"
    replay.roll_cube("left", "half")
    assert seen(replay, "back") == "11back"
    replay.roll_cube("right", "half")
    assert seen(replay, "front") == "01front"


def test_look_says_the_same_as_in_the_real_run(replay):
    real, _ = make_backend()
    assert all(replay.look(w).text == real.look(w).text for w in ("left", "right", "front", "back"))


def test_attempts(replay):
    out = replay.solve_cube([])
    assert out.text == NOT_VALID and not out.ends_turn                      # a second try, as in the real run
    out = replay.solve_cube(READING)
    assert out.text.startswith("turns: ") and out.ends_turn
    assert replay.attempts == [(False, False), (True, True)] and case_passes(replay.attempts)


def test_a_valid_but_wrong_reading_ends_the_case(replay):
    assert replay.solve_cube(solved_reading()).ends_turn
    assert replay.attempts == [(True, False)]


def test_only_the_tools_for_reading(replay):
    tools = {t.name: t for t in eval_tools(replay)}
    assert list(tools) == ["look", "roll_cube", "solve_cube", "say"]
    assert tools["roll_cube"].input_schema["properties"]["direction"]["enum"] == ["half"]


def test_wrong_stickers():
    assert wrong_stickers(READING, STATE) == []
    assert len(wrong_stickers(solved_reading(), STATE)) == sum(a != b for a, b in zip(SOLVED, STATE))
    assert wrong_stickers("rubbish", STATE) is None
    assert faces_to_facelets(READING) == STATE
