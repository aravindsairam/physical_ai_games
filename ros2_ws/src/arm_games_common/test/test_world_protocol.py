import pytest
from arm_games_common.world_protocol import *

def test_command_round_trip():
    text = encode_command(7, "glide", **{"from": "e2", "to": "e4"})
    assert decode_command(text) == (7, "glide", {"from": "e2", "to": "e4"})

def test_result_round_trip():
    assert decode_result(encode_result(7, False, "unknown square")) == (7, False, "unknown square")

def test_state_round_trip():
    objs = [{"id": "block", "kind": "block", "xyz": [0.25, -0.1, 0.015],
             "quat_xyzw": [0, 0, 0, 1], "up_z": 1.0}]
    assert decode_state(encode_state(12.5, objs)) == (12.5, objs)

def test_decode_rejects_garbage():
    for bad in ("not json", "[]", '{"cmd": "x"}'):
        with pytest.raises(ValueError):
            decode_command(bad)
