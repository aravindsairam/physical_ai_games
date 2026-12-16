import numpy as np
import pytest

from arm_games_agent.picture_audit import wrong_squares
from arm_games_common.geometry import BoardGeometry
from arm_games_common.hand_camera import overview, project

cv2 = pytest.importorskip("cv2")
G = BoardGeometry(square=0.040, near_edge_x=0.14, board_z=-0.138, tray_origin=(0.06, -0.24, -0.138),
                  tray_pitch=0.04, tray_cols=4, spare_queen=(0.06, 0.24, -0.138))
CAMERA = overview(G)


def drawn(*squares, ghosts=(), shadow=False):
    """The overview as the hand sees it: pieces as a base disc and a leaning body."""
    image = np.full((1024, 1024, 3), 150, np.float32)
    if shadow:                                      # the hand's own soft shadow
        image -= 70 * np.exp(-((np.mgrid[:1024, :1024][0] - 800) ** 2 + (np.mgrid[:1024, :1024][1] - 512) ** 2) / 2e4)[..., None]
    for names, strength in ((squares, 1.0), (ghosts, 0.5)):
        for s in names:
            x, y, z = G.square_center(s)
            ring = [(x + 0.012 * np.cos(a), y + 0.012 * np.sin(a)) for a in np.linspace(0, 6.28, 24)]
            body = project(CAMERA, [(*p, z) for p in ring] + [(*p, z + 0.034) for p in ring])
            layer = np.zeros(image.shape[:2], np.uint8)
            cv2.fillConvexPoly(layer, cv2.convexHull(body.astype(np.int32)), 1)
            image[layer == 1] = image[layer == 1] * (1 - strength) + 40 * strength
    return image.clip(0, 255).astype(np.uint8)


def wrong(image, expected):
    return wrong_squares(image, expected, G, CAMERA)


def test_matching_picture():
    assert wrong(drawn("e2", "a8", "d4"), {"e2": "P", "a8": "r", "d4": "q"}) == []


def test_the_hands_shadow_is_not_a_piece():
    assert wrong(drawn("e2", shadow=True), {"e2": "P"}) == []


def test_missing_and_extra_pieces_are_found():
    found = wrong(drawn("e2", "h5"), {"e4": "P", "h5": "R"})     # a piece nobody expects also leans into e1
    assert {"e2", "e4"} <= set(found) <= {"e1", "e2", "e4"}


def test_a_faint_ghost_counts_as_wrong():
    assert "h3" in wrong(drawn("e2", ghosts=["h3"]), {"e2": "P"})


def test_a_tall_piece_leaning_over_an_empty_square_is_not_a_piece_there():
    assert wrong(drawn("d7", "d2", "a5"), {"d7": "q", "d2": "Q", "a5": "k"}) == []
