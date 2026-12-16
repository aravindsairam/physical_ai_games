from arm_games_skills.settle import StillnessDetector


def feed(detector, samples):
    return [detector.update(t, positions) for t, positions in samples]


def test_still_after_holding_long_enough():
    d = StillnessDetector(tolerance=0.001, hold_s=0.1)
    assert feed(d, [(0.0, [1.0]), (0.05, [1.0]), (0.11, [1.0005])]) == [False, False, True]


def test_movement_restarts_the_clock():
    d = StillnessDetector(tolerance=0.001, hold_s=0.1)
    assert feed(d, [(0.0, [1.0]), (0.09, [1.01]), (0.12, [1.01]), (0.2, [1.01])]) == [False, False, False, True]


def test_slow_drift_is_movement():
    d = StillnessDetector(tolerance=0.001, hold_s=0.1)
    assert not any(feed(d, [(i * 0.05, [i * 0.0008]) for i in range(20)]))


def test_any_joint_counts():
    d = StillnessDetector(tolerance=0.001, hold_s=0.1)
    assert feed(d, [(0.0, [0.0, 0.0]), (0.1, [0.0, 0.5])]) == [False, False]
