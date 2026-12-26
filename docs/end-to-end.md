# End-to-End Guide

This page traces one complete user turn through the five modules in `agent/`,
from keystrokes in the terminal to the final printed cost summary.

```mermaid
flowchart TD
  CLI["cli.py · run_repl()<br/>read input, handle /commands"] --> TURN["loop.py · AgentLoop.run_turn()<br/>append user message"]
  TURN --> API["loop.py · _call_api()<br/>client.messages.create(model, tools, thinking, messages)"]
  API --> TRACK["tracker.py · CostTracker.record()<br/>price input, output, cache write/read"]
  TRACK --> HIST["append response.content verbatim<br/>emit thinking & text blocks"]
  HIST --> STOP{"response.stop_reason"}
  STOP -- "tool_use" --> EXEC["tools.py · execute_tool()<br/>shell / read_file / write_file / web_search"]
  EXEC --> RES["append [tool_result, ...] as one user msg"]
  RES -- "iteration < 20" --> API
  RES -- "iteration == 20" --> WARN["emit iteration-cap warning & break"]
  STOP -- "pause_turn" --> API
  STOP -- "refusal / max_tokens" --> WARN2["emit warning & break"]
  STOP -- "end_turn / stop_sequence" --> FIN["cli.py finally:<br/>tracker.end_turn(), print turn + session cost"]
  WARN --> FIN
  WARN2 --> FIN
```

## Module map

| Stage | Module | Entry point | Responsibility |
| --- | --- | --- | --- |
| Entry point | `agent/__main__.py` | `python -m agent` | Calls `cli.main()` and exits with its return code |
| CLI & REPL | `agent/cli.py` | `main()`, `run_repl()`, `emit()` | Parses `--model`/`--max-tokens`, loads `.env`, renders events, catches SDK exceptions |
| ReAct loop | `agent/loop.py` | `AgentLoop.run_turn()` | Owns `self.messages`, calls Messages API, loops up to `MAX_ITERATIONS = 20` |
| Tool dispatch | `agent/tools.py` | `TOOLS`, `execute_tool()` | Publishes JSON schemas, validates arguments, runs 4 tools, never raises |
| Cost accounting | `agent/tracker.py` | `CostTracker`, `Usage` | Converts response `usage` to USD at per-call, per-turn, and session granularity |

---

## 1. Startup (`agent/cli.py`)

`main()` loads `.env` via `dotenv.load_dotenv()`, parses `--model` (defaulting
to `AGENT_MODEL` or `claude-opus-4-8`) and `--max-tokens` (defaulting to
`AGENT_MAX_TOKENS` or `16000`), warns if `ANTHROPIC_API_KEY` is unset (the SDK
can still use `ANTHROPIC_AUTH_TOKEN` or an `ant auth login` profile), creates
`anthropic.Anthropic()`, and constructs `AgentLoop`.

## 2. User input and slash commands (`run_repl`)

Each prompt reads a line from `input("\nyou> ")`:

- Empty lines are ignored.
- `/help`, `/reset`, `/cost`, `/quit`, and `/exit` are handled locally without
  touching the API.
- `Ctrl+D` (`EOFError`) exits cleanly and prints the session total.
- `Ctrl+C` at the prompt prints a reminder; `Ctrl+C` mid-turn aborts the turn
  and reminds you that `/reset` is available if history ended mid-task.
- Any other text is passed to `agent.run_turn(user_input, emit)`.

## 3. One API round trip (`AgentLoop._call_api`)

`run_turn` appends `{"role": "user", "content": user_input}` to `self.messages`
and enters `for iteration in range(1, MAX_ITERATIONS + 1):`.

Each iteration calls:

```python
self.client.messages.create(
    model=self.model,
    max_tokens=self.max_tokens,
    system=self.system_prompt,
    thinking={"type": "adaptive", "display": "summarized"},
    tools=TOOLS,
    messages=self.messages,
)
```

Right after the response returns:

1. `self.tracker.record(response.usage)` computes the call's token counts and
   cost, adds them to both `self.tracker.turn` and `self.tracker.session`, and
   emits a `usage` event such as `[1/20] in=850 out=120 cost=$0.0014`.
2. `self.messages.append({"role": "assistant", "content": response.content})`
   stores the **complete** list of returned blocks (thinking, text, and
   `tool_use`) verbatim.
3. `_emit_content()` sends any `thinking` blocks as dimmed `~ ...` lines and
   any `text` blocks as normal output.

## 4. Branching on `stop_reason`

`AgentLoop.run_turn()` handles every `stop_reason` explicitly:

- **`"tool_use"`**: calls `_run_tools(response.content, emit)`, which runs each
  `tool_use` block via `execute_tool()` and collects matching `tool_result`
  dicts keyed by `tool_use_id`. All results are appended in a **single**
  `{"role": "user", "content": tool_results}` message. If `iteration == 20`, a
  warning is emitted and the loop breaks (leaving valid history where every
  `tool_use` has a paired `tool_result`).
- **`"pause_turn"`**: continues the loop immediately so re-sending the history
  resumes the server-paused turn.
- **`"refusal"`**: formats `response.stop_details` (category and explanation,
  when present), emits a `warning`, and breaks.
- **`"max_tokens"`**: emits a truncation warning and breaks.
- **`"end_turn"` / `"stop_sequence"`**: breaks cleanly.

## 5. Turn wrap-up (`cli.py` `finally` block)

Whether `run_turn()` finishes normally or raises an SDK exception
(`AuthenticationError`, `RateLimitError`, `APIStatusError`,
`APIConnectionError`), the `finally` block calls `agent.tracker.end_turn()`.
If at least one API call succeeded (`turn.api_calls > 0`), it prints both the
turn summary and the running session summary:

```text
turn:    in=1,870 out=215 cache_read=600 cost=$0.0030 calls=2
session: in=1,870 out=215 cache_read=600 cost=$0.0030 calls=2
```
