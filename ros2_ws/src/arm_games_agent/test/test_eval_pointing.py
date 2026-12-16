import pytest
from fake_claude import PNG, FakeClient, response, tool_use

from arm_games_agent.claude_loop import ToolOutput
from arm_games_agent.eval_pointing import TARGETS, ask_to_point, summary
from arm_games_agent.events import EventLog
from arm_games_agent.spend import SpendTracker
from arm_games_common.geometry import BoardGeometry
from arm_games_common.hand_camera import close_views, project

CLAUDE = {"model": "claude-opus-5-5", "effort": "high", "max_tokens": 16000,
          "prices_usd_per_mtok": {"claude-opus-5-5": {"input": 4, "output": 20, "cache_read": 0.2, "cache_write": 5}}}
G = BoardGeometry(square=0.040, near_edge_x=0.14, board_z=-0.138, tray_origin=(0.06, -0.24, -0.138),
                  tray_pitch=0.04, tray_cols=4, spare_queen=(0.06, 0.24, -0.138))


class Hand:
    def __init__(self):
        self.camera, self.looked = None, []

    def look(self, where):
        self.looked.append(where)
        self.camera = close_views(G, where)[0]
        return ToolOutput(f"close view of {where}", images_png=[PNG])


def ask(tmp_path, column, row, looks=("e7",)):
    calls = [response([tool_use(w, "look", {"where": w})], "tool_use") for w in looks]
    calls.append(response([tool_use("p", "pick", {"column": column, "row": row, "piece": "pawn"})], "tool_use"))
    client, hand = FakeClient(calls), Hand()
    x, y, _ = G.square_center("e7")
    result = ask_to_point(client, CLAUDE, "e7", "pawn", (x + 0.003, y), hand, G, EventLog(tmp_path),
                          SpendTracker(CLAUDE["prices_usd_per_mtok"], 5.0))
    return result, client


def test_error_is_measured_from_the_pieces_true_foot(tmp_path):
    x, y, z = G.square_center("e7")
    column, row = project(close_views(G, "e7")[0], [(x + 0.003, y, z)])[0]
    result, _ = ask(tmp_path / "1", round(column), round(row))
    assert result["error_mm"] < 0.3
    column, row = project(close_views(G, "e7")[0], [(x + 0.003, y + 0.006, z)])[0]
    result, _ = ask(tmp_path / "2", round(column), round(row))
    assert result["error_mm"] == pytest.approx(6.0, abs=0.3) and result["across_mm"] == pytest.approx(6.0, abs=0.3)


def test_claude_is_told_only_which_piece_to_point_at(tmp_path):
    _, client = ask(tmp_path, 512, 512)
    text = client.calls[0]["messages"][0]["content"][0]["text"]
    assert "pawn" in text and "e7" in text and not any(ch.isdigit() and ch not in "7" for ch in text)
    assert [t["name"] for t in client.calls[0]["tools"]] == ["look", "pick"]


def test_pointing_without_a_picture_is_not_a_result(tmp_path):
    result, _ = ask(tmp_path, 512, 512, looks=())
    assert result["error_mm"] is None


def test_summary_and_targets():
    ok, text = summary([{"error_mm": 1.0}, {"error_mm": 4.0}, {"error_mm": 2.0}])
    assert ok and "median 2.0 mm" in text and "3/3" in text
    assert not summary([{"error_mm": 1.0}, {"error_mm": 9.0}])[0] and not summary([{"error_mm": None}])[0]
    assert len(TARGETS) == 12 and {name for _, name in TARGETS} == {"pawn", "rook", "knight", "bishop", "queen", "king"}
