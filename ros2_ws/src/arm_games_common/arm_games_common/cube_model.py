"""A 3x3 cube as 54 letters, in the order and orientation the kociemba solver uses.

The letters name faces: the sticker "R" is the colour of the right face's centre.
"""
import random

FACES = "URFDLB"
SOLVED = "".join(f * 9 for f in FACES)
FACE_NORMAL = {"R": (1, 0, 0), "L": (-1, 0, 0), "U": (0, 0, 1), "D": (0, 0, -1), "F": (0, -1, 0), "B": (0, 1, 0)}
COLOUR_OF_FACE = {"U": "white", "R": "red", "F": "green", "D": "yellow", "L": "orange", "B": "blue"}
FACE_OF_COLOUR = {colour: face for face, colour in COLOUR_OF_FACE.items()}
# Where the sticker in row r, column c of each face sits, on a -1..1 grid.
_PLACE = {
    "U": lambda r, c: (-1 + c, 1 - r, 1), "R": lambda r, c: (1, -1 + c, 1 - r), "F": lambda r, c: (-1 + c, -1, 1 - r),
    "D": lambda r, c: (-1 + c, -1 + r, -1), "L": lambda r, c: (-1, 1 - c, 1 - r), "B": lambda r, c: (1 - c, 1, 1 - r),
}
_QUARTERS = {"": 1, "'": -1, "2": 2}


def facelet_positions() -> list[tuple[tuple[int, int, int], tuple[int, int, int]]]:
    """For each of the 54 letters: the small cube it is on, and which way it faces."""
    return [(_PLACE[f](r, c), FACE_NORMAL[f]) for f in FACES for r in range(3) for c in range(3)]


def _dot(a, b) -> int:
    return sum(x * y for x, y in zip(a, b))


def _quarter(v, n) -> tuple[int, int, int]:
    """v after a clockwise quarter turn, seen from outside, about the axis n."""
    along = _dot(n, v)
    cross = (n[1] * v[2] - n[2] * v[1], n[2] * v[0] - n[0] * v[2], n[0] * v[1] - n[1] * v[0])
    return tuple(a * along - c for a, c in zip(n, cross))


def _quarter_map(face: str) -> list[int]:
    """new[i] = old[map[i]] for a clockwise quarter turn of one face."""
    spots = facelet_positions()
    index, n = {spot: i for i, spot in enumerate(spots)}, FACE_NORMAL[face]
    source = list(range(54))
    for i, (position, normal) in enumerate(spots):
        if _dot(position, n) == 1:
            source[index[_quarter(position, n), _quarter(normal, n)]] = i
    return source


_MAPS = {f: _quarter_map(f) for f in FACES}


def turn(state: str, face: str, quarters: int = 1) -> str:
    """Turn one face clockwise, as seen looking straight at it, by this many quarters."""
    if face not in _MAPS:
        raise ValueError(f"unknown face {face!r}")
    if len(state) != 54:
        raise ValueError("a cube has 54 stickers")
    for _ in range(quarters % 4):
        state = "".join(state[i] for i in _MAPS[face])
    return state


def parse_moves(text: str) -> list[tuple[str, int]]:
    moves = []
    for word in text.split():
        if word[0] not in _MAPS or word[1:] not in _QUARTERS:
            raise ValueError(f"not a cube move: {word!r}")
        moves.append((word[0], _QUARTERS[word[1:]]))
    return moves


def apply_moves(state: str, moves: list[tuple[str, int]]) -> str:
    for face, quarters in moves:
        state = turn(state, face, quarters)
    return state


def scramble_moves(n: int, seed: int) -> list[tuple[str, int]]:
    """n random turns, never the same face twice in a row."""
    rng, moves = random.Random(seed), []
    while len(moves) < n:
        face = rng.choice(FACES)
        if not moves or moves[-1][0] != face:
            moves.append((face, rng.choice((1, -1, 2))))
    return moves


def is_solved(state: str) -> bool:
    return state == SOLVED
