from arm_games_agent.chess_prompt import SYSTEM_PROMPT, build_turn_message
from arm_games_agent.chess_tools import TOOL_NAMES


def test_prompt_mentions_every_tool_and_the_orientation():
    for name in TOOL_NAMES:
        assert name in SYSTEM_PROMPT, name
    for phrase in ("black", "rank 8", "file a", "right", "queen", "hand"):
        assert phrase in SYSTEM_PROMPT


def test_turn_message_is_only_text_so_claude_has_to_look_for_itself():
    content = build_turn_message(move_number=2, score_sheet="1. e4 e5", notes=["plan: castle"])
    assert [c["type"] for c in content] == ["text"]
    assert "1. e4 e5" in content[0]["text"] and "plan: castle" in content[0]["text"]
    assert "white has just moved" in content[0]["text"].lower()


def test_prompt_asks_for_a_comment_every_turn():
    assert "once in every turn" in SYSTEM_PROMPT


def test_every_turn_message_asks_for_a_sentence_to_the_audience():
    content = build_turn_message(move_number=1, score_sheet="", notes=[])
    assert "say" in content[0]["text"] and "audience" in content[0]["text"]


def test_prompt_explains_pointing():
    for phrase in ("column", "row", "1024", "foot", "heads lean"):
        assert phrase in SYSTEM_PROMPT
