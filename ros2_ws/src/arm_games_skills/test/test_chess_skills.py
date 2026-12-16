import pytest

from arm_games_common.hand_camera import camera_from_tcp, project
from arm_games_skills.chess_skills import *
from arm_games_skills.pick_place import *
from fakes import FakeMotion
from test_geometry_fixture import G          # the BoardGeometry from Task 1's test, board_z = 0.0

def make(**kw):
    m = FakeMotion(**kw)
    return ChessSkills(m, G, safe_height=0.16), m

def pointing_at(s, m, square, dx=0.0, dy=0.0):
    """Look closely at a square; the pixel of a spot there, as someone with perfect eyes would point."""
    assert s.look_at(square).ok
    x, y, z = G.square_center(square)
    column, row = project(camera_from_tcp(*m.tcp_pose()), [(x + dx, y + dy, z)])[0]
    m.calls.clear()
    return {"column": column, "row": row}

def grab(s, m, square="e7", piece="pawn", **off):
    result = s.pick(**pointing_at(s, m, square, **off), piece=piece)
    return result

def test_pick_goes_where_the_picture_says_not_to_the_square_centre():
    s, m = make()
    assert grab(s, m, "e7", dx=0.006, dy=-0.005) == SkillResult(True, "holding something, from e7")
    assert m.calls[0] == ("grip", pytest.approx(0.013 + OPEN_MARGIN))
    assert m.calls[2] == ("move", pytest.approx((0.226, 0.015, 0.035 * 0.65), abs=1e-6), True)
    assert s.holding == "p"

def test_pick_uses_where_the_hand_really_was_not_where_it_was_sent():
    s, m = make()
    m.arm_error = 0.003
    grab(s, m, "e7")
    assert m.calls[2][1][:2] == pytest.approx((0.22, 0.02), abs=1e-6)

def test_pick_needs_a_picture_first_and_a_point_on_the_board():
    s, m = make()
    assert s.pick(column=512, row=512, piece="pawn") == SkillResult(False, LOOK_FIRST)
    assert m.calls == []
    s.look_at("board"); m.calls.clear()
    for column, row in ((5, 5), (1020, 5), (512, 1020)):
        assert s.pick(column=column, row=row, piece="pawn") == SkillResult(False, NOT_ON_BOARD)
    assert m.calls == []

def test_a_failed_look_leaves_no_picture_to_point_in():
    s, m = make()
    s.look_at("e4")
    m.fail_moves = {2, 3}
    assert not s.look_at("a1").ok
    assert s.pick(column=512, row=512, piece="pawn") == SkillResult(False, LOOK_FIRST)

def test_place_releases_at_the_held_piece_height():
    s, m = make()
    grab(s, m); m.calls.clear()
    assert s.place("e5") == SkillResult(True, RELEASED)
    assert m.calls[1] == ("move", pytest.approx((0.30, 0.02, 0.035 * 0.65 + 0.001)), True)
    assert s.holding is None

def test_place_without_holding_does_not_move():
    s, m = make()
    assert s.place("e5") == SkillResult(False, NOT_HOLDING)
    assert m.calls == []

def test_pick_while_holding_does_not_move():
    s, m = make()
    grab(s, m); m.calls.clear()
    assert s.pick(column=512, row=512, piece="pawn") == SkillResult(False, ALREADY_HOLDING)
    assert m.calls == []

def test_bad_arguments_do_not_move():
    s, m = make()
    s.look_at("e7"); m.calls.clear()
    assert s.pick(column=512, row=512, piece="dragon") == SkillResult(False, UNKNOWN_PIECE)
    for bad in ("left", None, float("nan"), True):
        assert s.pick(column=bad, row=512, piece="pawn") == SkillResult(False, NOT_ON_BOARD)
    assert m.calls == []

def test_failed_pick_is_not_holding():
    s, m = make(close_opening=0.0)
    assert grab(s, m) == SkillResult(False, "nothing in the gripper, reached down on e7")
    assert s.holding is None

def test_place_that_cannot_reach_still_holds():
    s, m = make()
    grab(s, m)
    m.fail_on_move = m._moves + 2
    assert s.place("e5") == SkillResult(False, NO_REACH)
    assert s.holding == "p"

def test_discard_uses_successive_tray_slots():
    s, m = make()
    for expected in (G.tray_slot(0), G.tray_slot(1)):
        grab(s, m); m.calls.clear()
        assert s.discard() == SkillResult(True, RELEASED)
        assert m.calls[0][1][:2] == pytest.approx(expected[:2])

def test_take_spare_queen():
    s, m = make()
    assert s.take_spare_queen() == SkillResult(True, HOLDING)
    assert s.holding == "q"
    assert m.calls[1][1][:2] == pytest.approx(G.spare_queen[:2])

def test_discard_stops_when_the_tray_is_full():
    s, m = make()
    for _ in range(16):
        grab(s, m); s.discard()
    grab(s, m); m.calls.clear()
    assert s.discard() == SkillResult(False, TRAY_FULL)
    assert m.calls == [] and s.holding == "p"

def test_reset_empties_the_hand_and_goes_home():
    s, m = make()
    grab(s, m); m.calls.clear()
    assert s.reset() == SkillResult(True, HOME)
    assert s.holding is None
    assert m.calls[0][0] == "grip" and m.calls[0][1] > 0.02 and m.calls[-1] == ("named", "ready")

def test_a_reset_empties_the_tray():
    """The pieces are all put back, so every slot is free again."""
    s, m = make()
    grab(s, m); s.discard(); grab(s, m); m.calls.clear(); s.discard()
    assert m.calls[0][1][:2] == pytest.approx(G.tray_slot(1)[:2])
    s.reset(); grab(s, m); m.calls.clear(); s.discard()
    assert m.calls[0][1][:2] == pytest.approx(G.tray_slot(0)[:2])

def test_a_reset_forgets_the_last_picture():
    s, m = make()
    at = pointing_at(s, m, "e7")
    s.reset()
    assert s.pick(**at, piece="pawn") == SkillResult(False, LOOK_FIRST)

def test_home_failure_is_reported():
    s, m = make()
    m.move_to_named = lambda name, speed=0.5: False
    assert s.home() == SkillResult(False, NO_REACH)

def test_look_at_board_and_square_point_the_camera():
    from arm_games_common.hand_camera import close_views, overview, tcp_for_camera
    s, m = make()
    assert s.look_at("board") == SkillResult(True, LOOKING)
    assert s.look_at("e4") == SkillResult(True, "looking, heads lean to the top")
    for call, quat, camera in zip(m.calls, m.quats, (overview(G), close_views(G, "e4")[0])):
        xyz, q = tcp_for_camera(camera)
        assert call == ("move", pytest.approx(xyz), False) and quat == pytest.approx(q)

def test_look_at_keeps_what_is_held_and_refuses_nonsense():
    s, m = make()
    grab(s, m); s.look_at("board")
    assert s.holding == "p"
    m.calls.clear()
    for where in ("z9", "", None, "the kitchen"):
        assert s.look_at(where) == SkillResult(False, UNKNOWN_SQUARE)
    assert m.calls == []

def test_look_at_that_cannot_reach():
    s, m = make()
    m.fail_moves = {1, 2}
    assert s.look_at("a1") == SkillResult(False, NO_REACH)

def test_look_at_tries_the_other_side_when_the_first_does_not_reach():
    s, m = make()
    m.fail_moves = {1}
    first_side = s.look_at("a5").message
    assert first_side in ("looking, heads lean to the top", "looking, heads lean to the bottom")
    assert len(m.calls) == 2 and m.calls[0] != m.calls[1]
