from dataclasses import replace
import pytest
from arm_games_common.geometry import BoardGeometry

G = BoardGeometry(square=0.040, near_edge_x=0.16, board_z=0.0,
                  tray_origin=(0.06, -0.24, 0.0), tray_pitch=0.04, tray_cols=4,
                  spare_queen=(0.06, 0.24, 0.0))

def test_square_centers():
    assert G.square_center("a8") == pytest.approx((0.18, -0.14, 0.0))
    assert G.square_center("h1") == pytest.approx((0.46, 0.14, 0.0))
    assert G.square_center("e7") == pytest.approx((0.22, 0.02, 0.0))
    assert G.square_center("e4") == pytest.approx((0.34, 0.02, 0.0))

def test_square_at_round_trip():
    for sq in ("a1", "h8", "d5"):
        x, y, _ = G.square_center(sq)
        assert G.square_at(x + 0.01, y - 0.01) == sq
    assert G.square_at(0.10, 0.0) is None

def test_bad_square_raises():
    with pytest.raises(ValueError):
        G.square_center("i9")

def test_tray_slots():
    assert G.tray_slot(0) == pytest.approx((0.06, -0.24, 0.0))
    assert G.tray_slot(5) == pytest.approx((0.10, -0.28, 0.0))

def test_piece_sizes_scale_with_square():
    assert G.grip_height("k") == pytest.approx(0.067 * 0.65)
    assert replace(G, square=0.036).piece_height("k") == pytest.approx(0.067 * 0.9)

def test_from_config_derives_board_z():
    cfg = {"sim": {"riser_height": 0.10},
           "board": {"square": 0.040, "near_edge_x": 0.16, "thickness": 0.012,
                     "tray_origin": [0.06, -0.24], "tray_pitch": 0.04, "tray_cols": 4,
                     "spare_queen": [0.06, 0.24]}}
    g = BoardGeometry.from_config(cfg)
    assert g.board_z == pytest.approx(-0.088)
    assert g.tray_origin == pytest.approx((0.06, -0.24, -0.088))

def test_grip_width_is_narrower_than_the_base_and_scales():
    for letter in "prnbqk":
        assert 0.008 < G.grip_width(letter) < G.base_diameter(letter)
    assert replace(G, square=0.036).grip_width("r") == pytest.approx(G.grip_width("r") * 0.9)
