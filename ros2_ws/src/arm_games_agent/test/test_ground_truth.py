from arm_games_agent.ground_truth import physical_board
from arm_games_common.geometry import BoardGeometry

G = BoardGeometry(square=0.040, near_edge_x=0.16, board_z=0.0,
                  tray_origin=(0.06, -0.24, 0.0), tray_pitch=0.04, tray_cols=4,
                  spare_queen=(0.06, 0.24, 0.0))

def obj(pid, kind, square, dx=0.0, up=1.0):
    x, y, z = G.square_center(square)
    return {"id": pid, "kind": kind, "xyz": [x + dx, y, z], "quat_xyzw": [0, 0, 0, 1], "up_z": up}

def test_upright_piece_on_square():
    assert physical_board([obj("p_e7", "p", "e5")], G) == {"e5": "p"}
def test_toppled_piece_is_dropped():
    assert physical_board([obj("p_e7", "p", "e5", up=0.5)], G) == {}
def test_off_centre_piece_is_dropped():
    assert physical_board([obj("p_e7", "p", "e5", dx=0.019)], G) == {}
def test_piece_in_tray_is_dropped():
    x, y, z = G.tray_slot(0)
    assert physical_board([{"id": "P_e2", "kind": "P", "xyz": [x, y, z], "quat_xyzw": [0, 0, 0, 1], "up_z": 1.0}], G) == {}
