"""One real, paid API turn (a few cents) to prove the request and the image results are accepted.

Run:  python3 -m arm_games_agent.smoke
"""
import tempfile

import anthropic
import cv2
import numpy as np
from arm_games_common.config import load_config

from .claude_loop import ClaudeLoop, ToolOutput, ToolSpec
from .events import EventLog
from .spend import SpendTracker


def main():
    cfg = load_config()["claude"]
    red = np.zeros((64, 64, 3), np.uint8)
    red[:] = (0, 0, 255)                        # BGR
    png = cv2.imencode(".png", red)[1].tobytes()
    seen = {}

    def finish(args):
        seen.update(args)
        return ToolOutput("ok", ends_turn=True)

    tools = [
        ToolSpec("look", "Take a picture of the card in front of you.",
                 {"type": "object", "properties": {}, "additionalProperties": False},
                 lambda _: ToolOutput("the card", images_png=[png])),
        ToolSpec("finish", "Report the colour of the card and finish.",
                 {"type": "object", "properties": {"colour": {"type": "string"}}, "required": ["colour"],
                  "additionalProperties": False}, finish),
    ]
    spend = SpendTracker(cfg["prices_usd_per_mtok"], cap_usd=0.50)
    loop = ClaudeLoop(anthropic.Anthropic(), model=cfg["model"], effort=cfg["effort"], max_tokens=4000,
                      system="You look at a card and report its colour.", tools=tools, max_tool_calls=6,
                      events=EventLog(tempfile.mkdtemp(prefix="arm_games_smoke_")), spend=spend)
    result = loop.run_turn([{"type": "text", "text": "Look at the card, then finish by naming its colour."}])
    print(f"status {result.status} after {result.tool_calls} tool calls {result.detail}")
    print(f"colour: {seen.get('colour')}")
    print(f"cost: ${spend.total_usd:.4f}")


if __name__ == "__main__":
    main()
