# Tutorial 02 · Token & cost accounting

Every Messages API response includes a `usage` object. Because one user turn
may take multiple iterations of the ReAct loop, `agent/tracker.py` aggregates
tokens and USD cost at three levels: **per API call**, **per user turn**, and
**per session**.

In this tutorial you will feed two synthetic `usage` objects into `CostTracker`
to verify how base tokens, cache writes (1.25×), and cache reads (0.10×) are
priced and rolled up.

---

## 1. Record two calls in a single turn

```python
from types import SimpleNamespace
from agent.tracker import CostTracker, PRICING

print("Priced models:", ", ".join(PRICING.keys()))

tracker = CostTracker("claude-opus-4-8")

call1 = tracker.record(SimpleNamespace(
    input_tokens=1_200,
    output_tokens=340,
    cache_creation_input_tokens=800,
    cache_read_input_tokens=0,
))
print("[1/20]", call1.summary())

call2 = tracker.record(SimpleNamespace(
    input_tokens=1_450,
    output_tokens=410,
    cache_creation_input_tokens=0,
    cache_read_input_tokens=1_900,
))
print("[2/20]", call2.summary())

turn = tracker.end_turn()
print("turn:   ", turn.summary())
print("session:", tracker.session.summary())
```

Output:

```text
Priced models: claude-fable-5, claude-opus-4-8, claude-opus-4-7, claude-opus-4-6, claude-sonnet-5, claude-sonnet-4-6, claude-haiku-4-5
[1/20] in=1,200 out=340 cache_write=800 cost=$0.0195
[2/20] in=1,450 out=410 cache_read=1,900 cost=$0.0185
turn:    in=2,650 out=750 cache_write=800 cache_read=1,900 cost=$0.0379 calls=2
session: in=2,650 out=750 cache_write=800 cache_read=1,900 cost=$0.0379 calls=2
```

## 2. Check the arithmetic

For `claude-opus-4-8`, `PRICING` sets input at `$5.00 / 1M` tokens and output
at `$25.00 / 1M` tokens (`CACHE_WRITE_MULT = 1.25`, `CACHE_READ_MULT = 0.10`):

- **Call 1**: `(1200 * 5 + 340 * 25 + 800 * 5 * 1.25) / 1e6 = $0.0195`
- **Call 2**: `(1450 * 5 + 410 * 25 + 1900 * 5 * 0.10) / 1e6 = $0.01845` (displayed as `$0.0185`)
- **Turn total**: `$0.0195 + $0.01845 = $0.03795` (displayed as `$0.0379` due to binary float formatting), with `calls=2`.

## 3. Turn reset vs. session persistence

Calling `tracker.end_turn()` returns the completed turn's `Usage` and resets
`tracker.turn` to a fresh `Usage()`, while `tracker.session` keeps accumulating
across turns — even if the user runs `/reset` to clear conversation history.

If you pass a model name not listed in `PRICING`, `CostTracker` still records
all token counts and prints `cost=$0.0000`.

---

Next: [Tutorial 03 · Stepping through the ReAct loop offline](mocked-loop.md).
