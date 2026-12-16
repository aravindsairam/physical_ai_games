import math, pytest
from arm_games_skills.poses import TCP_DOWN_QUAT, quat_multiply, top_down_quat

def test_zero_yaw_is_tcp_down():
    assert top_down_quat(0.0) == pytest.approx(TCP_DOWN_QUAT)

def test_quarter_yaw():
    s = math.sin(math.pi / 4)
    expected = quat_multiply((0.0, 0.0, s, s), TCP_DOWN_QUAT)
    assert top_down_quat(math.pi / 2) == pytest.approx(expected)

def test_quat_multiply_identity():
    q = (0.1, 0.2, 0.3, 0.927)
    assert quat_multiply((0, 0, 0, 1), q) == pytest.approx(q)

def test_quat_multiply_order():
    # a quarter turn about x then about z (world order: z * x) sends y to z, which z leaves alone
    s = math.sin(math.pi / 4)
    assert quat_multiply((0, 0, s, s), (s, 0, 0, s)) == pytest.approx((0.5, 0.5, 0.5, 0.5))
