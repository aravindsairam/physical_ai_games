"""Running cost of the API calls, in US dollars."""

FIELDS = {"input": "input_tokens", "output": "output_tokens",
          "cache_read": "cache_read_input_tokens", "cache_write": "cache_creation_input_tokens"}


class SpendTracker:
    def __init__(self, prices: dict[str, dict[str, float]], cap_usd: float):
        self.prices, self.cap_usd = prices, cap_usd
        self.total_usd = 0.0

    def add(self, model: str, usage) -> float:
        price = self.prices[model]
        cost = sum((getattr(usage, field, 0) or 0) * price[name] for name, field in FIELDS.items()) / 1_000_000
        self.total_usd += cost
        return cost

    def over_cap(self) -> bool:
        return self.total_usd >= self.cap_usd
