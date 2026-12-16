import numpy as np, pytest
from arm_games_common.geometry import PIECE_HEIGHT, PIECE_BASE_DIAMETER
from arm_games_sim.chess_pieces import build_piece_mesh, lathe_profile

@pytest.mark.parametrize("kind", list("prnbqk"))
def test_piece_dimensions(kind):
    points, counts, indices = build_piece_mesh(kind)
    assert points[:, 2].min() == pytest.approx(0.0, abs=1e-9)
    assert points[:, 2].max() == pytest.approx(PIECE_HEIGHT[kind], abs=1e-6)
    assert np.hypot(points[:, 0], points[:, 1]).max() == pytest.approx(PIECE_BASE_DIAMETER[kind] / 2, abs=1e-6)
    assert sum(counts) == len(indices) and max(indices) < len(points)

def test_profiles_are_all_different():
    assert len({tuple(lathe_profile(k)) for k in "prnbqk"}) == 6

def test_scale():
    points, _, _ = build_piece_mesh("k", scale=0.9)
    assert points[:, 2].max() == pytest.approx(PIECE_HEIGHT["k"] * 0.9, abs=1e-6)

@pytest.mark.parametrize("kind", list("prnbqk"))
def test_colliders_match_the_visible_shape_where_the_fingers_close(kind):
    # at each height the fingers touch, the widest collider point along y is within 1 mm of the visible one
    from arm_games_sim.chess_pieces import collider_parts
    points, _, _ = build_piece_mesh(kind)
    grip = PIECE_HEIGHT[kind] * 0.65
    above_tip = lambda p: p[p[:, 2] >= grip - 0.010][:, 1].max()
    assert above_tip(np.vstack(collider_parts(kind))) == pytest.approx(above_tip(points), abs=0.001)

@pytest.mark.parametrize("kind", list("prnbqk"))
def test_collider_parts_fit_a_convex_hull(kind):
    from arm_games_sim.chess_pieces import collider_parts
    parts = collider_parts(kind)
    assert all(4 <= len(p) <= 64 for p in parts)
    assert np.vstack(parts)[:, 2].min() == pytest.approx(0.0, abs=1e-9)
    assert np.vstack(parts)[:, 2].max() == pytest.approx(PIECE_HEIGHT[kind], abs=1e-6)

@pytest.mark.parametrize("kind", list("prnbqk"))
def test_grip_width_is_what_the_fingers_meet(kind):
    # the widest part, along y, of everything above the fingertips (10 mm below the grip height)
    from arm_games_common.geometry import PIECE_GRIP_WIDTH
    points, _, _ = build_piece_mesh(kind, segments=48)
    tip = PIECE_HEIGHT[kind] * 0.65 - 0.010
    assert 2 * points[points[:, 2] >= tip][:, 1].max() == pytest.approx(PIECE_GRIP_WIDTH[kind], abs=0.0005)


def test_a_bishop_does_not_look_like_a_pawn_from_above():
    """Seen from the hand, the head decides: a pawn's is a ball, a bishop's runs up to a thin point."""
    def width_below_top(kind, drop):
        points, _, _ = build_piece_mesh(kind)
        near = np.abs(points[:, 2] - (PIECE_HEIGHT[kind] - drop)) < 0.0012
        return 2 * np.hypot(points[near][:, 0], points[near][:, 1]).max()
    assert width_below_top("p", 0.003) > 0.009
    assert width_below_top("b", 0.003) < 0.005
