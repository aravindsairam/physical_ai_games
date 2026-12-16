"""From the faces Claude read to a list of turns, by a conventional two-phase solver. Claude-facing."""
from collections import Counter

import kociemba
from arm_games_common.cube_model import COLOUR_OF_FACE, FACE_OF_COLOUR, FACES, SOLVED, parse_moves

COLOURS = tuple(COLOUR_OF_FACE[f] for f in FACES)
# The faces around each face, clockwise, starting with the one above it in the solver's own layout.
CLOCKWISE_NEIGHBOURS = {"U": "BRFL", "R": "UBDF", "F": "URDL", "D": "FRBL", "L": "UFDB", "B": "ULDR"}
DIRECTION = {1: "cw", -1: "ccw", 2: "half"}


SHORT = 11                      # looking for an answer this short is quick; deeper takes minutes


class InvalidCube(ValueError):
    """No real cube looks like this."""


def _solver_layout(face) -> tuple[str, str]:
    """One reading as its face letter and nine letters, turned the way the solver holds that face."""
    try:
        centre, top = FACE_OF_COLOUR[face["centre"]], FACE_OF_COLOUR[face["top"]]
        rows = [[FACE_OF_COLOUR[c] for c in row] for row in face["rows"]]
        turns = CLOCKWISE_NEIGHBOURS[centre].index(top)
    except (KeyError, TypeError, ValueError) as error:
        raise InvalidCube(f"not a face: {error}") from error
    if [len(row) for row in rows] != [3, 3, 3] or rows[1][1] != centre:
        raise InvalidCube("a face is three rows of three around its centre")
    for _ in range(turns):
        rows = [list(row) for row in zip(*rows[::-1])]      # a quarter turn clockwise
    return centre, "".join(sum(rows, []))


def faces_to_facelets(faces) -> str:
    if not isinstance(faces, list) or len(faces) != 6:
        raise InvalidCube("a cube has six faces")
    read = dict(_solver_layout(face) for face in faces)
    if len(read) != 6:
        raise InvalidCube("two faces have the same centre")
    facelets = "".join(read[f] for f in FACES)
    if set(Counter(facelets).values()) != {9}:
        raise InvalidCube("each colour appears nine times")
    return facelets


def solve_facelets(facelets: str) -> list[tuple[str, str]]:
    if facelets == SOLVED:                      # the solver would return a long way of doing nothing
        return []
    try:
        answer = kociemba.solve(facelets)
    except ValueError as error:
        raise InvalidCube(str(error)) from error
    # Its first answer can be a long way round, and the arms pay for every turn.
    for depth in range(1, min(SHORT, len(answer.split()) - 1) + 1):
        try:
            answer = kociemba.solve(facelets, max_depth=depth)
            break
        except ValueError:
            continue
    moves = parse_moves(answer)
    return [(COLOUR_OF_FACE[face], DIRECTION[quarters]) for face, quarters in moves]


def format_turns(turns: list[tuple[str, str]]) -> str:
    return ", ".join(f"{colour} {direction}" for colour, direction in turns) or "already solved"
