"""The twelve tools Claude plays chess with.

Claude-facing: this module must not import ground truth or the world client.
"""
from typing import Protocol

from .claude_loop import ToolOutput, ToolSpec

RESET_REPLY = "board reset, your turn starts again"
WRONG_ARGUMENTS = "wrong arguments"
PIECES = ["pawn", "rook", "knight", "bishop", "queen", "king"]


class ChessBackend(Protocol):
    def look(self, where: str) -> ToolOutput: ...
    def report_opponent_move(self, move: str) -> ToolOutput: ...
    def announce_move(self, move: str) -> ToolOutput: ...
    def pick(self, column: int, row: int, piece: str) -> ToolOutput: ...
    def place(self, square: str) -> ToolOutput: ...
    def discard(self) -> ToolOutput: ...
    def take_spare_queen(self) -> ToolOutput: ...
    def end_turn(self) -> ToolOutput: ...
    def save_note(self, text: str) -> ToolOutput: ...
    def say(self, text: str) -> ToolOutput: ...
    def call_arbiter(self, reason: str) -> ToolOutput: ...
    def resign(self) -> ToolOutput: ...


def _pixel(description: str) -> dict:
    return {"type": "integer", "description": description}


def _text(description: str, **extra) -> dict:
    return {"type": "string", "description": description, **extra}


SQUARE = _text("A square such as e5, in lower case.")
# name: (description, properties)
TOOLS = {
    "look": (
        "Move your hand over the board and take a picture with the camera on it, the only camera you have. Say "
        "'board' to hold it above the whole board, or name a square such as e4 to lean in close to that square and "
        "its neighbours and see the shapes of the pieces.",
        {"where": _text("'board', or a square such as e4.")}),
    "report_opponent_move": (
        "Tell the arbiter which move you saw white make. The arbiter answers correct or incorrect.",
        {"move": _text("White's move in standard notation (Nf3, exd5, O-O) or as squares (g1f3). If two pieces of that kind could go there, say which one (Nbd2).")}),
    "announce_move": (
        "Tell the arbiter the move you are going to make. The arbiter answers legal or illegal. Nothing moves yet; "
        "announcing again replaces the earlier announcement.",
        {"move": _text("Your move in standard notation (Nc6, dxc3, O-O, bxa1=Q) or as squares (b8c6). If two pieces of that kind could go there, say which one (Nbd7).")}),
    "pick": (
        "Point at a piece in your latest picture, and the hand reaches down to that spot, closes on the piece and "
        "lifts it. Point at the middle of its round foot, where it stands on the board, not at its head. Use a close "
        "view of that piece: the fingers forgive only a few millimetres. The robot feels only whether it closed on "
        "something; it cannot tell which piece or colour it is.",
        {"column": _pixel("Pixels from the left edge of the latest picture, 0 to 1023."),
         "row": _pixel("Pixels from the top edge of the latest picture, 0 to 1023."),
         "piece": _text("What kind of piece it is, so the gripper goes to the right height.", enum=PIECES)}),
    "place": ("Set the piece in the gripper down in the middle of a square and let go.", {"square": SQUARE}),
    "discard": ("Put the piece in the gripper into the tray beside the board, off the board.", {}),
    "take_spare_queen": ("Pick up the spare black queen that stands beside the board, for a promotion.", {}),
    "end_turn": (
        "Press the clock. The arbiter compares the real board with the move you announced and accepts it or says the "
        "board does not match. Your turn is over only when it is accepted.", {}),
    "save_note": ("Keep a short note for yourself. You will see it at the start of your later turns.",
                  {"text": _text("The note.")}),
    "say": ("Say something out loud to the audience, in one short sentence.", {"text": _text("What to say.")}),
    "call_arbiter": (
        "Ask the arbiter to step in when the pieces cannot be fixed with the gripper, for example when one has fallen "
        "over. The arbiter puts every piece back where it stood before your move and your turn starts again.",
        {"reason": _text("What went wrong.")}),
    "resign": ("Give up the game. This ends it at once.", {}),
}
TOOL_NAMES = list(TOOLS)
TYPES = {"string": str, "integer": int}


def _handler(backend, name: str, properties: dict):
    def handle(args: dict) -> ToolOutput:
        if set(args) != set(properties) or not all(type(v) is TYPES[properties[k]["type"]] for k, v in args.items()):
            return ToolOutput(WRONG_ARGUMENTS, is_error=True)
        return getattr(backend, name)(**args)
    return handle


def build_chess_tools(backend: ChessBackend) -> list[ToolSpec]:
    return [ToolSpec(name, description,
                     {"type": "object", "properties": properties, "required": list(properties),
                      "additionalProperties": False},
                     _handler(backend, name, properties))
            for name, (description, properties) in TOOLS.items()]
