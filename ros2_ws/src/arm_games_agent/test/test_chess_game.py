import chess
import pytest
from fakes import G, FakeCamera, FakeEvents, FakeSkills, FakeWorld

from arm_games_agent.chess_backend import RealChessBackend
from arm_games_agent.chess_game import ChessGame
from arm_games_agent.chess_referee import ChessReferee
from arm_games_agent.claude_loop import TurnResult
from arm_games_agent.console import ASK_RETRY, Interrupt
from arm_games_skills.world_client import WorldError


class Fixture:
    pass


def accepted_turn(move, notes=()):
    def play(f):
        for note in notes:
            f.backend.save_note(note)
        assert f.backend.announce_move(move).text == "legal"
        f.world.squares = f.referee.expected_after_pending()
        assert f.backend.end_turn().text == "accepted"
        return TurnResult("ended", 3)
    return play


def arbiter_turn(announce=None):
    def play(f):
        if announce:
            f.backend.announce_move(announce)
        assert f.backend.call_arbiter("a pawn fell").ends_turn
        return TurnResult("ended", 1)
    return play


def resign_turn(f):
    f.backend.resign()
    return TurnResult("ended", 1)


def owner_types(word):
    def play(f):
        setattr(f.interrupt, word, True)
        assert f.backend.look("board").ends_turn
        return TurnResult("ended", 1)
    return play


def make_game(lines, black_turns=()):
    f = Fixture()
    f.referee, f.skills, f.world = ChessReferee(), FakeSkills(), FakeWorld()
    f.events, f.interrupt = FakeEvents(), Interrupt()
    f.backend = RealChessBackend(referee=f.referee, skills=f.skills, camera=FakeCamera(), world=f.world, geom=G,
                                 events=f.events, interrupt=f.interrupt)
    f.written, f.prompts, f.contents, f.loops_made = [], [], [], 0
    f.active_during_turn = []
    turns, lines = list(black_turns), list(lines)

    class FakeLoop:
        def run_turn(self, content):
            f.contents.append(content)
            f.active_during_turn.append(f.interrupt.active)
            turn = turns.pop(0)
            return turn(f) if callable(turn) else turn

    def make_loop():
        f.loops_made += 1
        return FakeLoop()

    def read_line(prompt):
        f.prompts.append(prompt)
        return lines.pop(0)

    game = ChessGame(referee=f.referee, backend=f.backend, world=f.world, skills=f.skills, events=f.events,
                     interrupt=f.interrupt, make_loop=make_loop, read_line=read_line, write=f.written.append)
    return game, f


def test_garbage_input_is_rejected_and_reprompted():
    game, f = make_game(lines=["", "xyz", "e5", "e7e8", "e4", "quit"], black_turns=[accepted_turn("e5")])
    assert game.run() == "quit"
    assert f.written.count("not a legal move, try again") == 4
    assert f.referee.score_sheet() == "1. e4 e5"


def test_white_promotion_without_a_piece_or_to_a_knight_is_rejected():
    game, f = make_game(lines=[])
    f.referee.board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    assert game.play_white("a7a8") is False and game.play_white("a8=N") is False
    assert f.world.sent == [] and f.referee.board.turn == chess.WHITE


def test_white_move_is_sent_to_the_world():
    game, f = make_game(lines=["e4", "quit"], black_turns=[accepted_turn("e5")])
    game.run()
    assert f.world.sent[0] == ("glide", {"from": "e2", "to": "e4"})


def test_each_black_turn_uses_a_new_loop():
    game, f = make_game(lines=["e4", "Nf3", "quit"], black_turns=[accepted_turn("e5"), accepted_turn("Nc6")])
    game.run()
    assert f.loops_made == 2


def test_claude_is_never_told_whites_move():
    game, f = make_game(lines=["e4", "Nf3", "quit"], black_turns=[accepted_turn("e5"), accepted_turn("Nc6")])
    game.run()
    texts = [c["text"] for content in f.contents for c in content if c["type"] == "text"]
    assert not any("Nf3" in t for t in texts)
    assert "e4" not in f.contents[0][0]["text"] and "1. e4 e5" in f.contents[1][0]["text"]


def test_arbiter_reset_restores_position_before_blacks_move_and_restarts():
    game, f = make_game(lines=["e4", "quit"], black_turns=[arbiter_turn(announce="c5"), accepted_turn("e5")])
    game.run()
    fen_after_white = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    assert ("set_position", {"fen": fen_after_white}) in f.world.sent
    assert ("reset", {}) in f.skills.calls                  # the hand forgets what it held
    assert game.resets == 1 and f.loops_made == 2
    assert f.referee.score_sheet() == "1. e4 e5"


def test_an_announcement_does_not_survive_a_reset():
    def ends_without_announcing(f):
        assert f.backend.end_turn().text == "announce your move first"
        return TurnResult("cap_reached", 1)
    game, f = make_game(lines=["e4", "quit"], black_turns=[arbiter_turn(announce="c5"), ends_without_announcing])
    assert game.run() == "quit"


def test_api_error_pauses_and_retry_replays_the_turn():
    game, f = make_game(lines=["e4", "what", "retry", "quit"],
                        black_turns=[TurnResult("api_error", 3, "no network"), accepted_turn("e5")])
    game.run()
    assert any(e["kind"] == "paused" and e["status"] == "api_error" for e in f.events.emitted)
    assert any("no network" in w for w in f.written)
    assert game.resets == 1 and f.referee.score_sheet() == "1. e4 e5"


def test_quit_at_a_pause():
    game, f = make_game(lines=["e4", "quit"], black_turns=[TurnResult("refused", 0)])
    assert game.run() == "quit" and f.referee.score_sheet() == "1. e4"


def test_owner_reset_and_quit_during_claudes_turn():
    game, f = make_game(lines=["e4", "quit"], black_turns=[owner_types("reset"), accepted_turn("e5")])
    assert game.run() == "quit" and game.resets == 1 and f.interrupt.reset is False
    game, f = make_game(lines=["e4"], black_turns=[owner_types("quit")])
    assert game.run() == "quit" and game.resets == 0


def test_interrupts_are_listened_to_only_while_claude_moves():
    game, f = make_game(lines=["e4", "quit"], black_turns=[accepted_turn("e5")])
    game.run()
    assert f.active_during_turn == [True] and f.interrupt.active is False


def test_owner_reset_at_the_prompt():
    game, f = make_game(lines=["reset", "help", "quit"])
    game.run()
    assert f.world.sent == [("set_position", {"fen": chess.STARTING_FEN})] and game.resets == 1


def test_no_turn_starts_with_a_picture_and_notes_carry_over():
    game, f = make_game(lines=["e4", "Nf3", "quit"],
                        black_turns=[accepted_turn("e5", notes=["castle early"]), accepted_turn("Nc6")])
    game.run()
    assert [[c["type"] for c in content] for content in f.contents] == [["text"], ["text"]]
    assert "castle early" in f.contents[1][0]["text"]


def test_checkmate_ends_the_game():
    game, f = make_game(lines=["f3", "g4"], black_turns=[accepted_turn("e5"), accepted_turn("Qh4#")])
    assert game.run() == "0-1"
    assert f.events.emitted[-1] == {"kind": "game_over", "result": "0-1"}


def test_white_checkmate_ends_the_game_without_a_black_turn():
    game, f = make_game(lines=["e4", "Bc4", "Qh5", "Qxf7#"],
                        black_turns=[accepted_turn("e5"), accepted_turn("Nc6"), accepted_turn("Nf6")])
    assert game.run() == "1-0" and f.loops_made == 3


def test_resign():
    game, _ = make_game(lines=["e4"], black_turns=[resign_turn])
    assert game.run() == "black resigned"


def test_arm_goes_home_after_an_accepted_move():
    game, f = make_game(lines=["e4", "quit"], black_turns=[accepted_turn("e5")])
    game.run()
    assert f.skills.calls[-1] == ("home", {})


def test_a_failed_glide_falls_back_to_resetting_the_board():
    game, f = make_game(lines=["e4", "quit"], black_turns=[accepted_turn("e5")])
    real_send = f.world.send

    def send(name, **args):
        if name == "glide":
            raise WorldError("no piece on e2")
        real_send(name, **args)
    f.world.send = send
    game.run()
    assert f.world.sent[0][0] == "set_position" and game.resets == 1


@pytest.mark.parametrize("status", ["cap_reached", "spend_cap", "stopped_without_ending"])
def test_other_endings_pause_too(status):
    game, f = make_game(lines=["e4", "quit"], black_turns=[TurnResult(status, 40)])
    assert game.run() == "quit" and "paused" in f.events.kinds()


def interrupted_by(word):
    def play(f):
        setattr(f.interrupt, word, True)
        return TurnResult("interrupted", 1)
    return play


def test_owner_reset_between_calls_puts_the_board_back_without_asking():
    game, f = make_game(lines=["e4", "quit"], black_turns=[interrupted_by("reset"), accepted_turn("e5")])
    assert game.run() == "quit"
    assert game.resets == 1 and f.prompts.count(ASK_RETRY) == 0


def test_owner_quit_between_calls_ends_the_game():
    game, f = make_game(lines=["e4"], black_turns=[interrupted_by("quit")])
    assert game.run() == "quit" and game.resets == 0


def test_claude_cannot_call_the_arbiter_for_ever():
    """Each reset starts a new paid conversation, so after a few the owner is asked."""
    game, f = make_game(lines=["e4", "retry", "quit"], black_turns=[arbiter_turn()] * 4 + [accepted_turn("e5")])
    assert game.run() == "quit"
    assert f.prompts.count(ASK_RETRY) == 1 and f.loops_made == 5
    paused = [e for e in f.events.emitted if e["kind"] == "paused"]
    assert len(paused) == 1 and paused[0]["status"] == "too_many_resets"


WHITE_HAS_TWO_QUEENS = "4k3/P7/8/8/8/8/8/Q2QK3 w - - 0 1"


def test_white_cannot_promote_when_both_queens_are_on_the_board():
    game, f = make_game(lines=[])
    f.referee.board = chess.Board(WHITE_HAS_TWO_QUEENS)
    assert game.play_white("a8=Q") is False
    assert f.world.sent == []
