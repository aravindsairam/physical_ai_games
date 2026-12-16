"""Does the hand's overview show the position it should? For checks and tests, never for a game.

Claude's eyesight can only be judged on pictures that are right.
"""
import cv2
import numpy as np
from arm_games_common.geometry import FILES, RANKS, BoardGeometry
from arm_games_common.hand_camera import project

PATCH = 64                      # each square is straightened to this many pixels
MIDDLE = 0.36                   # of a square, each way from its centre: clear of the lines between squares
SOLID, FAINT = 60.0, 38.0       # edge strength: above is a piece, below is bare board, between is a ghost
MIN_VISIBLE = 0.35              # of a square, to judge that it is empty


def wrong_squares(image, expected: dict[str, str], geom: BoardGeometry, camera) -> list[str]:
    """Squares where the picture and {square: kind} disagree on whether a piece stands there.

    Pieces have sharp outlines. The hand's own shadow also darkens squares but has soft edges.
    """
    grey = cv2.GaussianBlur(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    hidden = {square: _silhouette(grey.shape, geom, camera, square, kind.lower()) for square, kind in expected.items()}
    wrong = []
    for square in (f + r for f in FILES for r in RANKS):
        straighten = _straighten(geom, camera, square)
        patch = cv2.warpPerspective(grey, straighten, (PATCH, PATCH)).astype(np.float32)
        edges = cv2.magnitude(cv2.Sobel(patch, cv2.CV_32F, 1, 0), cv2.Sobel(patch, cv2.CV_32F, 0, 1))
        if square in expected:
            if np.percentile(edges, 98) < SOLID:
                wrong.append(square)
            continue
        covered = np.zeros((PATCH, PATCH), np.uint8)
        for mask in hidden.values():                # a tall neighbour may lean into this square
            covered |= cv2.warpPerspective(mask, straighten, (PATCH, PATCH))
        bare = covered == 0
        if bare.mean() >= MIN_VISIBLE and np.percentile(edges[bare], 98) > FAINT:
            wrong.append(square)
    return wrong


def _straighten(geom: BoardGeometry, camera, square: str) -> np.ndarray:
    x, y, z = geom.square_center(square)
    r = MIDDLE * geom.square
    corners = project(camera, [(x + r, y + r, z), (x + r, y - r, z), (x - r, y - r, z), (x - r, y + r, z)])
    target = np.float32([(0, 0), (PATCH, 0), (PATCH, PATCH), (0, PATCH)])
    return cv2.getPerspectiveTransform(corners.astype(np.float32), target)


def _silhouette(shape, geom: BoardGeometry, camera, square: str, letter: str) -> np.ndarray:
    """Where this piece hides the board, a little generous."""
    x, y, z = geom.square_center(square)
    r = geom.base_diameter(letter) / 2 + 0.003
    ring = [(x + r * np.cos(a), y + r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
    top = z + geom.piece_height(letter)
    mask = np.zeros(shape, np.uint8)
    outline = project(camera, [(*p, z) for p in ring] + [(*p, top) for p in ring])
    cv2.fillConvexPoly(mask, cv2.convexHull(outline.astype(np.int32)), 1)
    return cv2.dilate(mask, np.ones((5, 5), np.uint8))
