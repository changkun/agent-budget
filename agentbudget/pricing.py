"""Token usage of a session and its cost at list prices."""
from __future__ import annotations

from dataclasses import dataclass

KEYS = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")


class UsageError(RuntimeError):
    """The session's usage cannot be established from its output."""


@dataclass
class Usage:
    input: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    cache_read: int = 0
    output: int = 0

    def add(self, other: "Usage") -> "Usage":
        return Usage(*(getattr(self, k) + getattr(other, k) for k in KEYS))

    @property
    def input_side(self) -> tuple[int, int, int]:
        return self.input, self.cache_read, self.cache_write_5m + self.cache_write_1h

    @property
    def prompt(self) -> int:
        return sum(self.input_side)


def from_api(usage: dict) -> Usage:
    detail = usage.get("cache_creation") or {}
    written = usage.get("cache_creation_input_tokens") or 0
    w5, w1 = detail.get("ephemeral_5m_input_tokens"), detail.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        w5, w1 = 0, written       # the CLI writes 1h entries
    return Usage(usage.get("input_tokens") or 0, w5 or 0, w1 or 0,
                 usage.get("cache_read_input_tokens") or 0, usage.get("output_tokens") or 0)


def session_usage(events: list[dict], default_model: str) -> dict[str, Usage]:
    """Usage per model over a whole CLI session.

    The last result event carries cumulative totals per model. They are accepted only if the
    input-side counts equal the sum over the requests seen in the stream. (`usage` in a result
    event covers one turn, and only part of it when the session was stopped at its budget.)
    """
    requests: dict[str, tuple[str, Usage]] = {}
    totals = None
    for e in events:
        if e.get("type") == "assistant":
            msg = e.get("message") or {}
            if msg.get("id") and msg.get("usage"):
                requests[msg["id"]] = (msg.get("model") or default_model, from_api(msg["usage"]))
        elif e.get("type") == "result" and e.get("modelUsage"):
            totals = e["modelUsage"]
    seen: dict[str, Usage] = {}
    for model, u in requests.values():
        seen[model] = seen.get(model, Usage()).add(u)
    if totals is None:
        return seen               # killed before a result: output tokens are a lower bound
    out = {}
    for model, t in totals.items():
        written = t.get("cacheCreationInputTokens", 0)
        s = seen.get(model, Usage())
        w5 = min(s.cache_write_5m, written)
        out[model] = Usage(t.get("inputTokens", 0), w5, written - w5,
                           t.get("cacheReadInputTokens", 0), t.get("outputTokens", 0))
        if s.input_side != out[model].input_side:
            raise UsageError(f"{model}: stream {s.input_side} != totals {out[model].input_side}")
    return out


def cost(usage: dict[str, Usage], prices: dict[str, dict], cli_costs: dict[str, float]) -> float:
    """USD. A model priced by prompt length uses the CLI's own figure, because only the CLI
    knows the output of each request; every other model is priced from the table."""
    total = 0.0
    for model, u in usage.items():
        if model not in prices:
            raise UsageError(f"no price for {model}")
        p = prices[model]
        if "above_tier" in p:
            if cli_costs.get(model) is None:
                p = p["above_tier"]   # no figure: assume the higher rate
            else:
                total += cli_costs[model]
                continue
        total += sum(getattr(u, k) * p[k] for k in KEYS) / 1e6
    return total
