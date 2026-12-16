from fakes import FakeBackend

from arm_games_agent.chess_tools import build_chess_tools


def test_twelve_tools_in_order():
    names = [t.name for t in build_chess_tools(FakeBackend())]
    assert names == ["look", "report_opponent_move", "announce_move", "pick", "place", "discard",
                     "take_spare_queen", "end_turn", "save_note", "say", "call_arbiter", "resign"]


def test_schemas_are_closed_and_every_argument_is_required():
    for t in build_chess_tools(FakeBackend()):
        assert t.input_schema["additionalProperties"] is False
        assert t.input_schema["required"] == list(t.input_schema["properties"])
        assert len(t.description) > 20


def test_handlers_pass_arguments_by_name():
    tools = {t.name: t for t in build_chess_tools(FakeBackend())}
    assert tools["pick"].handler({"column": 512, "row": 640, "piece": "pawn"}).text == \
        "pick {'column': 512, 'row': 640, 'piece': 'pawn'}"
    assert tools["end_turn"].handler({}).text == "end_turn {}"


def test_wrong_arguments_are_an_error_result_without_a_call():
    tools = {t.name: t for t in build_chess_tools(FakeBackend())}
    good = {"column": 512, "row": 640, "piece": "pawn"}
    for change in ({"column": "512"}, {"row": None}, {"row": True}, {"piece": 3}, {"speed": 9}):
        out = tools["pick"].handler({**good, **change})
        assert out.is_error and out.text == "wrong arguments"
    assert tools["pick"].handler({"piece": "pawn"}).is_error and tools["place"].handler({"square": 5}).is_error


def test_pick_is_by_pointing_never_by_square():
    pick = {t.name: t for t in build_chess_tools(FakeBackend())}["pick"]
    assert pick.input_schema["properties"]["column"]["type"] == "integer"
    assert "square" not in pick.input_schema["properties"]


def test_look_names_the_board_and_squares():
    look = build_chess_tools(FakeBackend())[0]
    assert list(look.input_schema["properties"]) == ["where"]
    assert "board" in look.description and "e4" in look.description
