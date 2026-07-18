"""Token and dollar-cost accounting for the agent loop.

The Messages API reports usage per API call. One user *turn* may span several
API calls (one per ReAct iteration), so the tracker aggregates at three levels:
per call, per turn, and per session.
"""

from __future__ import annotations

from dataclasses import dataclass

# USD per million tokens. Cache writes bill at 1.25x the input rate (5-minute
# TTL), cache reads at 0.1x.
PRICING: dict[str, dict[str, float]] = {
    "claude-fable-5": {"input": 10.00, "output": 50.00},
    "claude-opus-4-8": {"input": 5.00, "output": 25.00},
    "claude-opus-4-7": {"input": 5.00, "output": 25.00},
    "claude-opus-4-6": {"input": 5.00, "output": 25.00},
    "claude-sonnet-5": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4-6": {"input": 3.00, "output": 15.00},
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
}
CACHE_WRITE_MULT = 1.25
CACHE_READ_MULT = 0.10


@dataclass
class Usage:
    """Token counts and cost for one API call, one turn, or the session."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0
    api_calls: int = 0

    def add(self, other: "Usage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_write_tokens += other.cache_write_tokens
        self.cache_read_tokens += other.cache_read_tokens
        self.cost_usd += other.cost_usd
        self.api_calls += other.api_calls

    def summary(self) -> str:
        parts = [
            f"in={self.input_tokens:,}",
            f"out={self.output_tokens:,}",
        ]
        if self.cache_write_tokens:
            parts.append(f"cache_write={self.cache_write_tokens:,}")
        if self.cache_read_tokens:
            parts.append(f"cache_read={self.cache_read_tokens:,}")
        parts.append(f"cost=${self.cost_usd:.4f}")
        if self.api_calls > 1:
            parts.append(f"calls={self.api_calls}")
        return " ".join(parts)


class CostTracker:
    """Accumulates usage across the ReAct loop and the whole session."""

    def __init__(self, model: str):
        self.model = model
        self.rates = PRICING.get(model)
        self.turn = Usage()
        self.session = Usage()

    def record(self, usage) -> Usage:
        """Record one API response's `usage` object; returns that call's Usage."""
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        call = Usage(
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_write_tokens=cache_write,
            cache_read_tokens=cache_read,
            cost_usd=self._cost(usage.input_tokens, usage.output_tokens, cache_write, cache_read),
            api_calls=1,
        )
        self.turn.add(call)
        self.session.add(call)
        return call

    def end_turn(self) -> Usage:
        """Close out the current turn; returns its aggregate usage."""
        finished, self.turn = self.turn, Usage()
        return finished

    def _cost(self, inp: int, out: int, cache_write: int, cache_read: int) -> float:
        if self.rates is None:
            return 0.0  # unknown model — tokens still tracked, cost shows $0
        return (
            inp * self.rates["input"]
            + out * self.rates["output"]
            + cache_write * self.rates["input"] * CACHE_WRITE_MULT
            + cache_read * self.rates["input"] * CACHE_READ_MULT
        ) / 1_000_000
