import json

import anthropic
import httpx2
import pytest
from fake_claude import PNG, FakeClient, response, text, tool_use, usage

from arm_games_agent.claude_loop import NUDGE_TEXT, ClaudeLoop, ToolOutput, ToolSpec, TurnResult
from arm_games_agent.events import EventLog
from arm_games_agent.spend import SpendTracker

PRICES = {"claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0}}
GO = [{"type": "text", "text": "go"}]
SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}


def spec(name, handler):
    return ToolSpec(name, f"the {name} tool", SCHEMA, handler)


def basic_tools():
    return [spec("look", lambda a: ToolOutput("top view", images_png=[PNG])),
            spec("say", lambda a: ToolOutput("ok")),
            spec("end_turn", lambda a: ToolOutput("accepted", ends_turn=True))]


def make_loop(client, tmp_path, tools=None, max_tool_calls=40, cap=100.0):
    return ClaudeLoop(client, model="claude-opus-5-5", effort="high", max_tokens=16000, system="be good",
                      tools=tools or basic_tools(), max_tool_calls=max_tool_calls,
                      events=EventLog(tmp_path), spend=SpendTracker(PRICES, cap))


def call(n, name, **args):
    return response([tool_use(f"tu_{n}", name, args)], "tool_use")


def events(tmp_path):
    return [json.loads(l) for l in (tmp_path / "events.jsonl").read_text().splitlines()]


def test_tool_result_shape_with_image(tmp_path):
    fake = FakeClient([call(1, "look", view="top"), call(2, "end_turn")])
    assert make_loop(fake, tmp_path).run_turn(GO) == TurnResult("ended", 2)
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "tu_1"
    assert result["content"][0] == {"type": "text", "text": "top view"}
    assert result["content"][1]["type"] == "image"
    assert result["content"][1]["source"]["media_type"] == "image/png"


def test_request_settings(tmp_path):
    fake = FakeClient([call(1, "end_turn")])
    make_loop(fake, tmp_path).run_turn(GO)
    kw = fake.calls[0]
    assert kw["model"] == "claude-opus-5-5" and kw["max_tokens"] == 16000 and kw["system"] == "be good"
    assert kw["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert kw["output_config"] == {"effort": "high"}
    assert kw["cache_control"] == {"type": "ephemeral"}
    assert kw["betas"] == ["server-side-fallback-2026-07-01"] and kw["fallbacks"] == "default"
    assert kw["messages"] == [{"role": "user", "content": GO}]
    assert kw["tools"][0] == {"name": "look", "description": "the look tool", "input_schema": SCHEMA}


def test_history_is_append_only(tmp_path):
    fake = FakeClient([call(1, "look"), call(2, "say"), call(3, "look"), call(4, "end_turn")])
    assert make_loop(fake, tmp_path).run_turn(GO) == TurnResult("ended", 4)
    for earlier, later in zip(fake.calls, fake.calls[1:]):
        assert later["messages"][:len(earlier["messages"])] == earlier["messages"]
        assert later["messages"][len(earlier["messages"])]["role"] == "assistant"


def test_two_tool_calls_in_one_response_get_one_result_message(tmp_path):
    both = response([text("looking"), tool_use("tu_1", "look", {}), tool_use("tu_2", "say", {})], "tool_use")
    fake = FakeClient([both, call(3, "end_turn")])
    assert make_loop(fake, tmp_path).run_turn(GO) == TurnResult("ended", 3)
    messages = fake.calls[1]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert [r["tool_use_id"] for r in messages[-1]["content"]] == ["tu_1", "tu_2"]


def test_nothing_runs_after_the_turn_has_ended(tmp_path):
    ran = []
    tools = basic_tools() + [spec("pick", lambda a: ran.append(1) or ToolOutput("holding something"))]
    both = response([tool_use("tu_1", "end_turn", {}), tool_use("tu_2", "pick", {})], "tool_use")
    assert make_loop(FakeClient([both]), tmp_path, tools).run_turn(GO) == TurnResult("ended", 1)
    assert ran == []


def test_cap_reached(tmp_path):
    fake = FakeClient([call(n, "say") for n in range(10)])
    assert make_loop(fake, tmp_path, max_tool_calls=3).run_turn(GO) == TurnResult("cap_reached", 3)


def test_refusal(tmp_path):
    assert make_loop(FakeClient([response([], "refusal")]), tmp_path).run_turn(GO) == TurnResult("refused", 0)


def test_output_cut_off(tmp_path):
    cut = response([tool_use("tu_1", "say", {})], "max_tokens")      # a half-written call must not run
    assert make_loop(FakeClient([cut]), tmp_path).run_turn(GO) == TurnResult("api_error", 0)


def test_api_error_keeps_its_reason(tmp_path):
    error = anthropic.APIConnectionError(message="no network", request=httpx2.Request("POST", "https://x"))
    result = make_loop(FakeClient([error]), tmp_path).run_turn(GO)
    assert result == TurnResult("api_error", 0) and "no network" in result.detail


def test_two_nudges_then_give_up(tmp_path):
    fake = FakeClient([response([text("hmm")], "end_turn") for _ in range(3)])
    assert make_loop(fake, tmp_path).run_turn(GO) == TurnResult("stopped_without_ending", 0)
    assert len(fake.calls) == 3
    nudges = [m for m in fake.calls[2]["messages"] if m["role"] == "user"][1:]
    assert [n["content"][0]["text"] for n in nudges] == [NUDGE_TEXT, NUDGE_TEXT]


def test_handler_exception_is_an_error_result(tmp_path):
    def broken(_):
        raise RuntimeError("secret coordinates 0.1 0.2")
    fake = FakeClient([call(1, "break"), call(2, "end_turn")])
    loop = make_loop(fake, tmp_path, basic_tools() + [spec("break", broken)])
    assert loop.run_turn(GO) == TurnResult("ended", 2)
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert result["content"] == [{"type": "text", "text": "tool failed: RuntimeError"}]


def test_unknown_tool_is_an_error_result(tmp_path):
    fake = FakeClient([call(1, "teleport"), call(2, "end_turn")])
    make_loop(fake, tmp_path).run_turn(GO)
    result = fake.calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True and result["content"][0]["text"] == "unknown tool"


def test_spend_cap(tmp_path):
    big = response([tool_use("tu_1", "say", {})], "tool_use", usage(input_tokens=1_000_000))
    assert make_loop(FakeClient([big]), tmp_path, cap=0.01).run_turn(GO) == TurnResult("spend_cap", 0)


def test_spend_counts_a_fallback_model_without_a_price(tmp_path):
    fake = FakeClient([response([tool_use("tu_1", "end_turn", {})], "tool_use", model="some-fallback")])
    loop = make_loop(fake, tmp_path)
    assert loop.run_turn(GO).status == "ended" and loop.spend.total_usd > 0


def test_events_written(tmp_path):
    make_loop(FakeClient([call(1, "look", view="top"), call(2, "end_turn")]), tmp_path).run_turn(GO)
    log = events(tmp_path)
    calls = [e for e in log if e["kind"] == "tool_call"]
    results = [e for e in log if e["kind"] == "tool_result"]
    assert calls[0]["name"] == "look" and calls[0]["input"] == {"view": "top"}
    assert results[0]["text"] == "top view" and results[0]["id"] == calls[0]["id"]
    assert (tmp_path / results[0]["images"][0]).read_bytes() == PNG
    assert any(e["kind"] == "spend" and e["total_usd"] > 0 for e in log)


def test_what_claude_writes_is_logged(tmp_path):
    fake = FakeClient([response([text("I see a knight on f3.")], "end_turn"), call(1, "end_turn")])
    make_loop(fake, tmp_path).run_turn(GO)
    assert [e["text"] for e in events(tmp_path) if e["kind"] == "text"] == ["I see a knight on f3."]


def test_thinking_is_logged_and_sent_back_unchanged(tmp_path):
    from types import SimpleNamespace
    thought = SimpleNamespace(type="thinking", thinking="The e2 pawn is gone, so e4.", signature="sig")
    silent = SimpleNamespace(type="thinking", thinking="", signature="sig2")
    fake = FakeClient([response([silent, thought, tool_use("tu_1", "say", {})], "tool_use"), call(2, "end_turn")])
    make_loop(fake, tmp_path).run_turn(GO)
    assert [e["text"] for e in events(tmp_path) if e["kind"] == "thinking"] == ["The e2 pawn is gone, so e4."]
    assert fake.calls[1]["messages"][1]["content"][:2] == [silent, thought]


def test_a_stop_is_noticed_before_the_next_paid_call(tmp_path):
    stopped = []
    fake = FakeClient([call(1, "look", view="top"), call(2, "end_turn")])
    tools = [spec("look", lambda a: stopped.append(1) or ToolOutput("seen"))]
    loop = ClaudeLoop(fake, model="claude-opus-5-5", effort="high", max_tokens=16000, system="s", tools=tools,
                      max_tool_calls=40, events=EventLog(tmp_path), spend=SpendTracker(PRICES, 100.0),
                      should_stop=lambda: bool(stopped))
    assert loop.run_turn(GO) == TurnResult("interrupted", 1)
    assert len(fake.calls) == 1
