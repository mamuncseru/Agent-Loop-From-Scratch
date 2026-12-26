# Concepts

This project keeps every part of an agent loop visible in plain Python. Five
ideas explain why `agent/` is structured the way it is.

---

## 1. ReAct without text parsing

The classic ReAct pattern alternates **Reason → Act → Observe**. Early agent
frameworks implemented it by prompting the model to write `Thought:`,
`Action:`, and `Observation:` strings and parsing them with regular
expressions.

With native tool calling on the Anthropic Messages API, those three steps map
directly to typed content blocks:

| ReAct step | Representation in `agent/loop.py` |
| --- | --- |
| **Reason** | `thinking` blocks (from `thinking={"type": "adaptive", "display": "summarized"}`) and `text` blocks emitted before tool calls |
| **Act** | `tool_use` blocks containing `id`, `name`, and parsed JSON `input` matching the schemas in `agent/tools.py` |
| **Observe** | `tool_result` dicts keyed by `tool_use_id`, with `content` (string) and `is_error` (bool), appended as the next `user` message |

The loop never parses natural language to decide whether to call a tool or
stop. It checks `response.stop_reason == "tool_use"`.

---

## 2. Stateless API, client-side history

The Messages API does not retain conversation state between requests. Every
iteration sends the entire `self.messages` list back to the server.

Three kinds of messages accumulate in `self.messages`:

1. **User turn**: `{"role": "user", "content": "<user text>"}`
2. **Assistant turn**: `{"role": "assistant", "content": response.content}`
3. **Tool observations**: `{"role": "user", "content": [tool_result, ...]}`

Two API invariants are enforced directly in `AgentLoop`:

- **Thinking blocks are preserved verbatim.** `response.content` is appended as
  returned — never stripped to text only. Dropping or editing thinking blocks
  invalidates the history on subsequent calls.
- **One `tool_result` per `tool_use`, in one user message.** `_run_tools()`
  iterates over all `tool_use` blocks in `response.content` and returns them in
  a single list. Splitting them into separate user messages violates the API
  contract and breaks parallel tool calls.

Calling `agent.reset()` (or `/reset` in the REPL) clears `self.messages` while
preserving `self.tracker.session` so you still see your total spend.

---

## 3. Total tool dispatch (`is_error` instead of exceptions)

Models occasionally hallucinate a tool name, omit a required parameter, pass an
integer where a string is expected, or invoke a shell command that exits
non-zero or times out.

In `agent/tools.py`, `execute_tool(name, tool_input)` is a total function: it
always returns `(content: str, is_error: bool)` and **never raises**.

- Unknown tool name → returns the list of valid tools with `is_error=True`.
- Non-dict input or missing/wrong-typed required parameter → returns a clear
  validation message with `is_error=True`.
- Shell non-zero exit code or 60-second timeout → returns stdout, stderr, and
  exit code (or timeout message) with `is_error=True`.
- Unexpected Python exception inside a handler → caught and formatted as
  `Tool <name> failed: <Type>: <message>` with `is_error=True`.
- Oversized output → truncated at `MAX_OUTPUT_CHARS = 20_000` characters so a
  single command cannot blow out the context window.

Because the error travels back inside a `tool_result` block with
`is_error: true`, the model can read the error message and fix its own call on
the next iteration.

---

## 4. Three-level cost accounting

One user turn can trigger anywhere from 1 to 20 Messages API calls, and each
call resends the growing conversation history. Reporting only the last call's
tokens hides the real cost of a multi-step turn.

`agent/tracker.py` tracks four token counters (`input_tokens`, `output_tokens`,
`cache_write_tokens`, `cache_read_tokens`) and computes USD cost using:

\[
\text{cost} = \frac{
  n_{\text{in}} \cdot r_{\text{in}}
  + n_{\text{out}} \cdot r_{\text{out}}
  + 1.25 \cdot n_{\text{cw}} \cdot r_{\text{in}}
  + 0.10 \cdot n_{\text{cr}} \cdot r_{\text{in}}
}{10^6}
\]

where \(r_{\text{in}}\) and \(r_{\text{out}}\) are the model's per-million
input and output rates from `PRICING`, `CACHE_WRITE_MULT = 1.25`, and
`CACHE_READ_MULT = 0.10`.

`CostTracker` maintains two `Usage` accumulators (`turn` and `session`) and
returns a third (`call`) from `record()`. Unknown model names still record
exact token counts and report `cost=$0.0000`.

---

## 5. Why `MAX_ITERATIONS = 20` appends results before stopping

If the model is still requesting tools on iteration 20, `run_turn()` executes
those tools and appends their `tool_result` blocks **before** emitting the cap
warning and breaking out of the loop:

```python
if response.stop_reason == "tool_use":
    tool_results = self._run_tools(response.content, emit)
    self.messages.append({"role": "user", "content": tool_results})
    if iteration == MAX_ITERATIONS:
        emit("warning", f"Iteration cap ({MAX_ITERATIONS}) reached — stopping this turn.")
        break
    continue
```

That guarantees the conversation history never ends on a dangling `tool_use`
block without a matching `tool_result`, so the user can immediately send a
follow-up message in the same session without getting an API validation error.
