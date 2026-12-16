"""Procedural chess pieces: a lathed body per kind, plus a horse's head and a king's cross.

NumPy only. Dimensions are metres for a 0.040 square. Each piece has a short
straight band at its widest point above the fingertips, so the flat fingers
hold it upright. Fingers close along y, so the knight looks along +x and offers
its two flat cheeks.
"""
import math

import numpy as np

MM = 0.001
# (radius, height) in millimetres, bottom to top.
PROFILES_MM = {
    "p": [(0, 0), (11, 0), (11, 3), (9, 6), (6, 10), (4.5, 16), (4.5, 22), (6, 24.5), (6.5, 26.5), (6.5, 30),
          (5.5, 32.5), (3.5, 34.4), (0, 35)],
    "r": [(0, 0), (13, 0), (13, 4), (10, 8), (8, 13), (7.5, 18), (7.5, 28), (9.5, 31), (9.5, 40), (0, 40)],
    "n": [(0, 0), (13, 0), (13, 4), (10.5, 8), (9, 13), (10, 18), (0, 18)],
    "b": [(0, 0), (13, 0), (13, 4), (9.5, 8), (6, 14), (4.8, 22), (4.8, 30), (6.8, 32), (6.8, 33.5), (5, 34.5),
          (6.6, 37.5), (7, 39), (7, 42), (4.8, 45.5), (2.2, 48), (1.2, 49.4), (1.9, 50.4), (1.5, 51.6), (0, 52)],
    "q": [(0, 0), (14, 0), (14, 4), (10.5, 9), (7, 16), (5.2, 26), (5.2, 38), (7.2, 41), (7.2, 42.5), (6, 44),
          (8.5, 51.5), (8.5, 55), (4, 55.6), (3, 57), (2.4, 59.2), (0, 60)],
    "k": [(0, 0), (15, 0), (15, 4), (11, 9), (7.5, 17), (5.8, 28), (5.8, 40), (7.8, 43), (7.8, 44.5), (6.5, 46),
          (8.5, 54.5), (8.5, 58), (4, 60), (0, 60)],
}
# Convex outlines in the (x, z) plane, extruded along y. The muzzle points to +x.
KNIGHT_CHEEK_MM = 5.0
KNIGHT_OUTLINES_MM = [
    [(-8, 18), (7, 18), (5, 30), (3, 41), (0, 45), (-5, 41.5), (-8.5, 32)],      # neck, mane and ear
    [(4.5, 29.5), (11.5, 31), (11.5, 35), (3, 41)],                                    # muzzle
]
KING_CROSS_MM = [((-1.4, -1.4, 59.5), (1.4, 1.4, 67)), ((-1.4, -4, 62.3), (1.4, 4, 64.9))]
COLLIDER_SEGMENTS = 24


def lathe_profile(kind: str) -> list[tuple[float, float]]:
    return [(r * MM, z * MM) for r, z in PROFILES_MM[kind]]


def _ring(radius: float, z: float, segments: int) -> np.ndarray:
    # Half a step of offset puts flat facets, not edges, towards +x, -x, +y and -y.
    angles = (np.arange(segments) + 0.5) * 2 * math.pi / segments
    return np.column_stack([radius * np.cos(angles), radius * np.sin(angles), np.full(segments, z)])


def _lathe(profile, segments: int):
    points, counts, indices, rings = [], [], [], []
    for radius, z in profile:
        start = sum(len(p) for p in points)
        if radius == 0:
            points.append(np.array([[0.0, 0.0, z]]))
            rings.append([start] * segments)
        else:
            points.append(_ring(radius, z, segments))
            rings.append(list(range(start, start + segments)))
    for low, high in zip(rings, rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            face = list(dict.fromkeys([low[i], low[j], high[j], high[i]]))
            counts.append(len(face))
            indices.extend(face)
    return np.vstack(points), counts, indices


def _prism(outline_xz, half_width: float):
    """An extruded outline (counter-clockwise seen from -y) as points and faces."""
    n = len(outline_xz)
    front = [(x, -half_width, z) for x, z in outline_xz]
    back = [(x, half_width, z) for x, z in outline_xz]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    faces += [[i, i + n, (i + 1) % n + n, (i + 1) % n] for i in range(n)]
    return np.array(front + back, dtype=float), [len(f) for f in faces], [i for f in faces for i in f]


def _extras(kind: str):
    """The parts that are not lathed: (points, counts, indices) each, in metres."""
    if kind == "n":
        return [_prism([(x * MM, z * MM) for x, z in o], KNIGHT_CHEEK_MM * MM) for o in KNIGHT_OUTLINES_MM]
    if kind == "k":
        return [_prism([(x0 * MM, z0 * MM), (x1 * MM, z0 * MM), (x1 * MM, z1 * MM), (x0 * MM, z1 * MM)], y1 * MM)
                for (x0, _, z0), (x1, y1, z1) in KING_CROSS_MM]
    return []


def build_piece_mesh(kind: str, scale: float = 1.0, segments: int = 32):
    """(points (N,3), face_vertex_counts, face_vertex_indices); the piece stands on z = 0."""
    points, counts, indices = _lathe(lathe_profile(kind), segments)
    for extra_points, extra_counts, extra_indices in _extras(kind):
        indices = indices + [i + len(points) for i in extra_indices]
        counts = counts + extra_counts
        points = np.vstack([points, extra_points])
    return points * scale, counts, indices


def collider_parts(kind: str, scale: float = 1.0) -> list[np.ndarray]:
    """Vertex clouds whose convex hulls together make the collision shape."""
    parts = []
    for (r0, z0), (r1, z1) in zip(lathe_profile(kind), lathe_profile(kind)[1:]):
        if z1 - z0 < 1e-9:
            continue
        rings = [_ring(r, z, COLLIDER_SEGMENTS) if r > 0 else np.array([[0.0, 0.0, z]])
                 for r, z in ((r0, z0), (r1, z1))]
        parts.append(np.vstack(rings) * scale)
    return parts + [points * scale for points, _, _ in _extras(kind)]
