"""One conversation with Claude: send, run the tools it asks for, repeat until the turn ends."""
import base64
from dataclasses import dataclass, field
from typing import Callable

import anthropic

from .events import EventLog
from .spend import SpendTracker

NUDGE_TEXT = "Your turn is not finished. Keep going, and end it with the tool for that."
MAX_NUDGES = 2


@dataclass
class ToolOutput:
    text: str
    images_png: list[bytes] = field(default_factory=list)
    is_error: bool = False
    ends_turn: bool = False


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    handler: Callable[[dict], ToolOutput]


@dataclass(frozen=True)
class TurnResult:
    status: str        # "ended", "cap_reached", "refused", "spend_cap", "api_error", "stopped_without_ending", "interrupted"
    tool_calls: int
    detail: str = field(default="", compare=False)      # for the owner, never for Claude


def image_block(png: bytes) -> dict:
    data = base64.standard_b64encode(png).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}


class ClaudeLoop:
    """The history only ever grows: earlier messages are never edited or dropped."""

    def __init__(self, client, *, model: str, effort: str, max_tokens: int, system: str,
                 tools: list[ToolSpec], max_tool_calls: int, events: EventLog, spend: SpendTracker,
                 should_stop: Callable[[], bool] = lambda: False):
        """should_stop is asked before every call to the API, as each one costs money."""
        self._client, self._model, self._events, self.spend = client, model, events, spend
        self._tools = {t.name: t for t in tools}
        self._max_tool_calls, self._should_stop = max_tool_calls, should_stop
        self._messages = []
        self._request = dict(
            model=model, max_tokens=max_tokens, system=system,
            tools=[{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools],
            thinking={"type": "adaptive", "display": "summarized"}, output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")

    def run_turn(self, user_content: list[dict]) -> TurnResult:
        self._say(user_content)
        calls = nudges = 0
        while True:
            if self._should_stop():
                return TurnResult("interrupted", calls)
            try:
                response = self._client.beta.messages.create(messages=self._messages, **self._request)
            except anthropic.APIError as error:
                return TurnResult("api_error", calls, f"{type(error).__name__}: {error}")
            self._count_cost(response)
            if response.stop_reason == "refusal":
                return TurnResult("refused", calls)
            if self.spend.over_cap():
                return TurnResult("spend_cap", calls, f"spent ${self.spend.total_usd:.2f}")
            self._messages.append({"role": "assistant", "content": response.content})

            for block in response.content:
                said = getattr(block, block.type, None) if block.type in ("text", "thinking") else None
                if said and said.strip():
                    self._events.emit(block.type, text=said)
            requests = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason == "tool_use" and requests:
                results = []
                for request in requests:
                    output = self._run_tool(request)
                    calls += 1
                    results.append(self._result_block(request, output))
                    if output.ends_turn:
                        return TurnResult("ended", calls)
                    if calls >= self._max_tool_calls:
                        return TurnResult("cap_reached", calls)
                self._say(results)
            elif response.stop_reason == "end_turn":
                if nudges == MAX_NUDGES:
                    return TurnResult("stopped_without_ending", calls)
                nudges += 1
                self._say([{"type": "text", "text": NUDGE_TEXT}])
            else:
                return TurnResult("api_error", calls, f"unexpected stop reason {response.stop_reason}")

    def _say(self, content: list[dict]) -> None:
        self._messages.append({"role": "user", "content": content})

    def _count_cost(self, response) -> None:
        # A fallback model may answer; without a listed price it is counted at the main model's.
        model = response.model if response.model in self.spend.prices else self._model
        cost = self.spend.add(model, response.usage)
        self._events.emit("spend", model=response.model, cost_usd=round(cost, 5),
                          total_usd=round(self.spend.total_usd, 5))

    def _run_tool(self, request) -> ToolOutput:
        self._events.emit("tool_call", id=request.id, name=request.name, input=request.input)
        tool = self._tools.get(request.name)
        if tool is None:
            output = ToolOutput("unknown tool", is_error=True)
        else:
            try:
                output = tool.handler(request.input)
            except Exception as error:              # only the class name: details could leak positions
                output = ToolOutput(f"tool failed: {type(error).__name__}", is_error=True)
        images = [self._events.save_image(png, request.name) for png in output.images_png]
        self._events.emit("tool_result", id=request.id, name=request.name, text=output.text,
                          images=images, is_error=output.is_error)
        return output

    @staticmethod
    def _result_block(request, output: ToolOutput) -> dict:
        block = {"type": "tool_result", "tool_use_id": request.id,
                 "content": [{"type": "text", "text": output.text}] + [image_block(p) for p in output.images_png]}
        if output.is_error:
            block["is_error"] = True
        return block
