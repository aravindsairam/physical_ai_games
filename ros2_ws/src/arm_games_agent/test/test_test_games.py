import chess

from arm_games_agent.test_games import REPLAY_GAME_SAN


def test_replay_game_covers_every_special_move_by_black():
    board, seen = chess.Board(), set()
    for san in REPLAY_GAME_SAN:
        move = board.parse_san(san)
        if board.turn == chess.BLACK:
            if board.is_en_passant(move):
                seen.add("en passant")
            elif board.is_capture(move):
                seen.add("capture")
            if board.is_castling(move):
                seen.add("castling")
            if move.promotion:
                seen.add("promotion")
        board.push(move)
    assert len(REPLAY_GAME_SAN) == 60
    assert seen == {"en passant", "capture", "castling", "promotion"}
