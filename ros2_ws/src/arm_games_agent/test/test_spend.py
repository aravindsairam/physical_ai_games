from types import SimpleNamespace

import pytest

from arm_games_agent.spend import SpendTracker

PRICES = {"claude-opus-5-5": {"input": 4.0, "output": 20.0, "cache_read": 0.20, "cache_write": 5.0}}


def test_cost():
    t = SpendTracker(PRICES, cap_usd=10.0)
    usage = SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000,
                            cache_read_input_tokens=2_000_000, cache_creation_input_tokens=0)
    assert t.add("claude-opus-5-5", usage) == pytest.approx(6.4)
    assert not t.over_cap()
    t.add("claude-opus-5-5", usage)
    assert t.total_usd == pytest.approx(12.8) and t.over_cap()


def test_unknown_model_raises():
    with pytest.raises(KeyError):
        SpendTracker(PRICES, 1.0).add("claude-unknown", SimpleNamespace(input_tokens=1, output_tokens=1))


def test_missing_cache_fields_count_as_zero():
    t = SpendTracker(PRICES, 1.0)
    assert t.add("claude-opus-5-5", SimpleNamespace(
        input_tokens=0, output_tokens=1_000, cache_read_input_tokens=None)) == pytest.approx(0.02)
