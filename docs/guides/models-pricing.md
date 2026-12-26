# Configuring models & pricing

You can switch Claude models and output token limits via CLI flags or
environment variables without editing code.

---

## Selecting a model and token cap

CLI flags take precedence over environment variables, which take precedence
over the defaults in `agent/loop.py`:

| Setting | CLI flag | Env var | Default |
| --- | --- | --- | --- |
| Model | `--model` | `AGENT_MODEL` | `claude-opus-4-8` |
| Max output tokens | `--max-tokens` | `AGENT_MAX_TOKENS` | `16000` |

Examples:

```bash
# Override via CLI flags
python -m agent --model claude-haiku-4-5 --max-tokens 8000

# Override via environment variables
AGENT_MODEL=claude-sonnet-4-6 AGENT_MAX_TOKENS=12000 python -m agent
```

---

## Built-in pricing table (`agent/tracker.py`)

`PRICING` in `agent/tracker.py` stores USD per million tokens. Prompt cache
writes are billed at `1.25×` the input rate (`CACHE_WRITE_MULT = 1.25`) and
cache reads at `0.10×` the input rate (`CACHE_READ_MULT = 0.10`).

| Model | Input ($ / 1M) | Output ($ / 1M) | Cache write ($ / 1M) | Cache read ($ / 1M) |
| --- | --- | --- | --- | --- |
| `claude-fable-5` | $10.00 | $50.00 | $12.50 | $1.00 |
| `claude-opus-4-8` | $5.00 | $25.00 | $6.25 | $0.50 |
| `claude-opus-4-7` | $5.00 | $25.00 | $6.25 | $0.50 |
| `claude-opus-4-6` | $5.00 | $25.00 | $6.25 | $0.50 |
| `claude-sonnet-5` | $3.00 | $15.00 | $3.75 | $0.30 |
| `claude-sonnet-4-6` | $3.00 | $15.00 | $3.75 | $0.30 |
| `claude-haiku-4-5` | $1.00 | $5.00 | $1.25 | $0.10 |

### Adding a new model to `PRICING`

If you pass a model string not present in `PRICING`, `CostTracker` still tracks
all four token counters accurately and reports `cost=$0.0000`. To add dollar
pricing for a new model, add one entry to `PRICING` in `agent/tracker.py`:

```python
PRICING["my-new-claude-model"] = {"input": 3.00, "output": 15.00}
```

### Adaptive thinking note

`AgentLoop._call_api()` passes:

```python
thinking={"type": "adaptive", "display": "summarized"}
```

If you target an older model that does not support adaptive thinking, adjust
the `thinking` parameter in `AgentLoop._call_api()` in `agent/loop.py`.
