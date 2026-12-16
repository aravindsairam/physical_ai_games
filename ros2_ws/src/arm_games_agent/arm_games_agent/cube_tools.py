"""The nine tools Claude solves the cube with.

Claude-facing: this module must not import ground truth or the world client.
"""
from typing import Protocol

from .claude_loop import ToolOutput, ToolSpec
from .cube_solver import COLOURS

ACCEPTED, NOT_SOLVED, NOT_VALID = "accepted", "not solved", "not a valid cube"
HELP_REPLY = "the cube was put back in its cradle; it may lie differently now, so look again"
OWNER_RESET_REPLY = "the owner put the cube back in its cradle and your last action was not carried out; it may lie " \
                    "differently now, so look again"
STOPPED_REPLY = "stopped by the owner"
WRONG_ARGUMENTS = "wrong arguments"


class CubeBackend(Protocol):
    def look(self, where: str) -> ToolOutput: ...
    def fetch_cube(self) -> ToolOutput: ...
    def roll_cube(self, arm: str, direction: str) -> ToolOutput: ...
    def solve_cube(self, faces: list) -> ToolOutput: ...
    def tell_robot(self, left: str, right: str) -> ToolOutput: ...
    def turn_face(self, colour: str, direction: str) -> ToolOutput: ...
    def declare_solved(self) -> ToolOutput: ...
    def say(self, text: str) -> ToolOutput: ...
    def ask_for_help(self, reason: str) -> ToolOutput: ...


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


def _one_of(values, description: str) -> dict:
    return {"type": "string", "enum": list(values), "description": description}


COLOUR = {"type": "string", "enum": list(COLOURS)}
DIRECTION = _one_of(("cw", "ccw", "half"), "cw is clockwise for someone looking straight at that face from outside.")
FACE = {
    "type": "object", "additionalProperties": False, "required": ["centre", "top", "rows"],
    "properties": {
        "centre": {**COLOUR, "description": "The face's middle sticker."},
        "top": {**COLOUR, "description": "The middle sticker of the neighbouring face that touches your first row."},
        "rows": {"type": "array", "minItems": 3, "maxItems": 3, "description": "First row first, each left to right.",
                 "items": {"type": "array", "minItems": 3, "maxItems": 3, "items": COLOUR}}}}
# name: (description, properties)
TOOLS = {
    "look": (
        "Move a hand up to one side of the cube and take a picture with the camera on it. The face you name stands "
        "upright in the middle of the picture, and the reply says which face is above it.",
        {"where": _one_of(("left", "right", "front", "back"), "Which face to look at.")}),
    "fetch_cube": (
        "The left arm picks the cube up from its mark on the table and sets it in the cradle. Only needed once, at "
        "the start.", {}),
    "roll_cube": (
        "One arm grips the whole cube, lifts it, rolls it as seen looking at that arm's own face, and sets it back. "
        "That face stays where it is and the four faces around it move on by a quarter or a half turn. It changes how "
        "the cube lies, not the puzzle.",
        {"arm": _one_of(("left", "right"), "Which arm does it."), "direction": DIRECTION}),
    "solve_cube": (
        "Give all 54 stickers you read to a solver program. It answers with the list of turns that solves the cube, "
        "or that this is not a valid cube, which means at least one sticker or neighbour is wrong.",
        {"faces": {"type": "array", "minItems": 6, "maxItems": 6, "items": FACE,
                   "description": "The six faces in any order, each held any way round."}}),
    "tell_robot": (
        "Tell the robot which middle stickers are on the cube's left and right faces now. It needs this before its "
        "first turn and again after the cube was put back for you. From then on it keeps track by itself.",
        {"left": COLOUR, "right": COLOUR}),
    "turn_face": (
        "Turn the face with this middle sticker. The robot brings the face up to one of the arms if it has to, then "
        "one arm holds the cube while the other turns the layer. It says how the cube lies afterwards.",
        {"colour": COLOUR, "direction": DIRECTION}),
    "declare_solved": ("Say that the cube is solved. A referee checks and answers accepted or not solved.", {}),
    "say": ("Say something out loud to the audience, in one short sentence.", {"text": _text("What to say.")}),
    "ask_for_help": (
        "Ask the owner to put the cube back in its cradle, for example when it was dropped. The stickers stay as they "
        "are. This is counted in front of the audience.",
        {"reason": _text("What went wrong.")}),
}


def _handler(backend, name: str, properties: dict):
    def handle(args: dict) -> ToolOutput:
        if not isinstance(args, dict) or set(args) != set(properties):
            return ToolOutput(WRONG_ARGUMENTS, is_error=True)
        return getattr(backend, name)(**args)
    return handle


def build_cube_tools(backend: CubeBackend) -> list[ToolSpec]:
    return [ToolSpec(name, description,
                     {"type": "object", "properties": properties, "required": list(properties),
                      "additionalProperties": False},
                     _handler(backend, name, properties))
            for name, (description, properties) in TOOLS.items()]
