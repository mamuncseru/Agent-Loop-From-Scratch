# Error handling & guardrails

Every boundary in `agent/` has an explicit failure path so a single bad tool
call, runaway loop, or transient API error does not leave the session in a
corrupted state.

---

## Tool-layer guardrails (`agent/tools.py`)

| Failure mode | Behaviour |
| --- | --- |
| Unknown tool name | Returns `Unknown tool: '...'. Available tools: [...]` with `is_error=True` |
| Non-object `tool_input` | Returns `Malformed tool input: expected a JSON object, got ...` with `is_error=True` |
| Missing / wrong-type parameter | `_require_str()` raises `ValueError`; `execute_tool()` catches it and returns `is_error=True` |
| Shell non-zero exit code | Returns stdout, stderr, and `[exit code: N]` with `is_error=True` |
| Shell hang | Times out after `SHELL_TIMEOUT_SECONDS = 60` seconds and returns `is_error=True` |
| Huge tool output | Truncated to `MAX_OUTPUT_CHARS = 20_000` characters with a `... [truncated at 20000 chars]` trailer |
| Missing `TAVILY_API_KEY` | `web_search` returns `TAVILY_API_KEY is not set — web_search is unavailable.` with `is_error=True` |
| Tavily HTTP / timeout error | 30 s request timeout; `requests.RequestException` caught and returned with `is_error=True` |
| Any unexpected exception | Caught by `execute_tool()` and returned as `Tool <name> failed: <Type>: <exc>` with `is_error=True` |

---

## Loop-layer guardrails (`agent/loop.py`)

| Condition | Behaviour |
| --- | --- |
| `stop_reason == "tool_use"` with no `tool_use` blocks | Appends a plain text nudge (`No tool calls were found in your last message. Please continue.`) so the turn can recover |
| Iteration cap (`MAX_ITERATIONS = 20`) | Executes and appends the 20th round's `tool_result` blocks first (keeping history valid), then emits a warning and breaks |
| `stop_reason == "pause_turn"` | Continues the loop transparently to resume |
| `stop_reason == "refusal"` | Emits a warning including `stop_details.category` and `stop_details.explanation` (when present) and breaks |
| `stop_reason == "max_tokens"` | Emits a truncation warning and breaks |

---

## CLI & API-layer guardrails (`agent/cli.py`)

`run_repl()` catches Anthropic SDK exceptions from most-specific to
most-general so the REPL stays alive across transient errors:

1. `anthropic.AuthenticationError` — instructs the user to set `ANTHROPIC_API_KEY` (referencing `.env.example`).
2. `anthropic.RateLimitError` — reads `exc.response.headers.get("retry-after", "?")` and prints the retry delay (note: the Anthropic SDK itself also retries 429/5xx with backoff before raising).
3. `anthropic.APIStatusError` — prints HTTP status code and error message.
4. `anthropic.APIConnectionError` — prints a network connectivity message.
5. `KeyboardInterrupt` — aborts the current turn and reminds the user to run `/reset` if history ended mid-task.

In all cases, the `finally` block calls `agent.tracker.end_turn()` and prints
turn and session usage whenever at least one API call completed.
