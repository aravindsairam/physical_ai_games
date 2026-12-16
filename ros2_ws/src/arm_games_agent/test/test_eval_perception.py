from fake_claude import PNG, FakeClient, response, tool_use

from arm_games_agent.claude_loop import ToolOutput
from arm_games_agent.eval_perception import cases, run_case, score
from arm_games_agent.events import EventLog
from arm_games_agent.spend import SpendTracker

CLAUDE = {"model": "claude-opus-5-5", "effort": "high", "max_tokens": 16000,
          "prices_usd_per_mtok": {"claude-opus-5-5": {"input": 4, "output": 20, "cache_read": 0.2, "cache_write": 5}}}
CASE = {"move_number": 2, "score_sheet": "1. e4 e5", "answer": "Nf3",
        "fen": "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"}


class Hand:
    def __init__(self):
        self.looked = []

    def look(self, where):
        self.looked.append(where)
        return ToolOutput("the whole board", images_png=[PNG])


def run(tmp_path, *answers, case=CASE):
    calls = [response([tool_use("a", "look", {"where": "board"})], "tool_use")]
    calls += [response([tool_use("b", "report_opponent_move", {"move": m})], "tool_use") for m in answers]
    client, hand = FakeClient(calls), Hand()
    result = run_case(client, CLAUDE, case, hand, EventLog(tmp_path), SpendTracker(CLAUDE["prices_usd_per_mtok"], 5.0))
    return result, client, hand


def test_score_counts_right_first_answers():
    assert score([{"right": True}, {"right": False}, {"right": True}]) == (2, 3)


def test_only_the_first_answer_counts_and_looks_are_recorded(tmp_path):
    result, client, hand = run(tmp_path / "1", "g1f3")
    assert result["right"] is True and result["looks"] == ["board"] == hand.looked and len(client.calls) == 2
    result, client, _ = run(tmp_path / "2", "Nc3", "Nf3")
    assert result["right"] is False and result["said"] == "Nc3" and len(client.calls) == 2


def test_claude_gets_what_a_real_turn_gets_and_not_the_answer(tmp_path):
    first = run(tmp_path, "Nf3")[1].calls[0]
    assert [c["type"] for c in first["messages"][0]["content"]] == ["text"]
    assert "Nf3" not in first["messages"][0]["content"][0]["text"]
    assert [t["name"] for t in first["tools"]] == ["look", "report_opponent_move"]


def test_an_ambiguous_answer_gets_the_same_second_chance_as_in_a_game(tmp_path):
    case = {**CASE, "fen": "4k3/8/8/8/8/5N2/8/1N2K3 w - - 0 1", "answer": "Nbd2"}
    result, _, _ = run(tmp_path, "Nd2", "Nbd2", case=case)
    assert result["right"] and result["said"] == "Nbd2" and result["ambiguous_first"] == "Nd2"


def test_thirty_cases_and_none_gives_its_answer_away():
    found = cases()
    assert len(found) == 30 and found[0]["score_sheet"] == "" and found[2]["answer"] == "c4"
    assert found[2]["score_sheet"] == "1. e4 d5 2. e5 d4"
