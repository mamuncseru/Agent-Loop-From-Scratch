# Agent Loop From Scratch

A CLI agent written in Python on the **raw Anthropic SDK** — no LangChain, no
agent framework, not even the SDK's tool-runner helper. The point is to show
that an "agent" is just a `while` loop around the Messages API with native
tool calling.

**Features**

- ReAct-style reason → act → observe loop with native `tool_use` / `tool_result` blocks
- 4 tools: `shell`, `read_file`, `write_file`, `web_search` (Tavily)
- Full conversation state kept client-side (the API is stateless)
- Token + dollar cost printed per API call, per turn, and per session
- Hard cap of **20 loop iterations** per user turn
- Malformed tool calls (unknown tool, bad parameters, tool crashes) are returned
  to the model as `is_error` tool results instead of crashing the agent

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env    # add ANTHROPIC_API_KEY and TAVILY_API_KEY

python -m agent                 # default model: claude-opus-4-8
python -m agent --model claude-haiku-4-5   # cheaper for experiments
```

Inside the REPL: `/help`, `/reset`, `/cost`, `/quit`.

## Loop architecture

The whole agent is one loop. A single *user turn* may take several round trips
to the API — each round trip is one **iteration** of the ReAct loop:

```
                 ┌──────────────────────────────────────────────────┐
                 │              conversation state                  │
                 │   messages = [user, assistant, user(tool), ...]  │
                 └──────────────┬───────────────────▲───────────────┘
                                │ full history      │ append
   user input ──► append ──►    ▼                   │
                 ┌──────────────────────────────┐   │
       ┌───────► │  Messages API call           │   │
       │         │  (model + tools + messages)  │   │
       │         └──────────────┬───────────────┘   │
       │                        │ response          │
       │                        ▼                   │
       │         ┌──────────────────────────────┐   │
       │         │ record usage → print tokens/$│   │
       │         │ append assistant content ────┼───┤
       │         └──────────────┬───────────────┘   │
       │                        │ stop_reason?      │
       │            ┌───────────┴─────────────┐     │
       │            │                         │     │
       │       "tool_use"                "end_turn" │
       │            │                         │     │
       │            ▼                         ▼     │
       │  ┌───────────────────────┐    final answer │
       │  │ REASON is in the      │    printed,     │
       │  │ response (thinking +  │    turn ends    │
       │  │ text); now ACT:       │                 │
       │  │ execute each tool_use │                 │
       │  │  • shell              │                 │
       │  │  • read_file          │                 │
       │  │  • write_file         │                 │
       │  │  • web_search (Tavily)│                 │
       │  └──────────┬────────────┘                 │
       │             │ OBSERVE: tool_result blocks  │
       │             │ (is_error=true if malformed) │
       │             └──────── append as user msg ──┘
       │
       └── loop, at most 20 iterations per user turn
```

The same flow as a Mermaid diagram (renders on GitHub):

```mermaid
flowchart TD
    U[user input] --> A[append to messages]
    A --> C["Messages API call\n(model + tools + full history)"]
    C --> T["track usage\nprint tokens + cost"]
    T --> S{stop_reason}
    S -- end_turn --> F[print final answer\nprint turn + session cost]
    S -- max_tokens / refusal --> W[warn and stop turn]
    S -- tool_use --> E["execute each tool_use block\nshell / read_file / write_file / web_search"]
    E --> R["build tool_result blocks\n(is_error=true on malformed calls)"]
    R --> M[append results as user message]
    M -- "< 20 iterations" --> C
    M -- "cap reached" --> W
```

### Why this is "ReAct"

The original ReAct pattern is *Reason → Act → Observe*, repeated. With native
tool calling the model does this without any prompt scaffolding:

| ReAct step | Where it lives here |
|---|---|
| **Reason** | The model's thinking + text blocks before a tool call (adaptive thinking is enabled, summarized) |
| **Act** | `tool_use` blocks — the model picks a tool and JSON arguments matching our schemas |
| **Observe** | We execute the tool and return a `tool_result` block keyed by `tool_use_id` |

No "Thought:/Action:/Observation:" text parsing — the API gives us typed
content blocks, and `stop_reason == "tool_use"` tells us whether to loop.

### Conversation state

The Messages API is stateless: every request re-sends the entire `messages`
list. The loop appends three kinds of entries:

1. `{"role": "user", "content": "<what you typed>"}`
2. `{"role": "assistant", "content": response.content}` — the **full** block
   list (thinking + text + tool_use), appended verbatim. Thinking blocks must
   be passed back unchanged; dropping or editing them breaks the next request.
3. `{"role": "user", "content": [tool_result, ...]}` — one `tool_result` per
   `tool_use` id, all in a single user message (required by the API, and
   splitting them would also discourage parallel tool calls).

`/reset` clears this list; session cost totals survive the reset.

### Cost tracking ([agent/tracker.py](agent/tracker.py))

Every response carries a `usage` object. The tracker converts it to dollars
using per-model rates (input, output, cache-write at 1.25×, cache-read at
0.1×) and aggregates at three levels:

```
[3/20] in=2,411 out=188 cache_read=1,904 cost=$0.0176     ← per API call
turn:    in=5,102 out=903 cost=$0.0481 calls=3            ← per user turn
session: in=18,336 out=2,977 cost=$0.1663 calls=11        ← running total
```

### Guardrails

- **Iteration cap** — at most 20 API calls per user turn. If the model still
  wants tools on iteration 20, the pending calls get error results (keeping the
  history valid: every `tool_use` has a `tool_result`) and the turn stops.
- **Malformed tool calls** — `execute_tool()` never raises. Unknown tool names,
  missing/wrong-typed parameters, timeouts, and tool crashes all come back as
  `tool_result` blocks with `is_error: true`, so the model sees what went wrong
  and self-corrects on the next iteration.
- **Stop reasons** — `refusal` (with `stop_details`) and `max_tokens` are
  surfaced as warnings; `pause_turn` transparently resumes.
- **API errors** — the CLI catches the SDK's typed exceptions
  (`AuthenticationError`, `RateLimitError`, `APIStatusError`,
  `APIConnectionError`) most-specific-first; the SDK itself retries 429/5xx
  with backoff.

## Project layout

```
agent/
├── cli.py       # REPL, slash commands, event rendering, error handling
├── loop.py      # the ReAct loop (this is the interesting file)
├── tools.py     # tool JSON schemas + dispatcher + 4 implementations
├── tracker.py   # token/cost accounting
└── __main__.py  # python -m agent
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Anthropic credentials (or an `ant auth login` profile) |
| `TAVILY_API_KEY` | — | Tavily key; without it `web_search` returns an error result |
| `AGENT_MODEL` | `claude-opus-4-8` | Any model in `tracker.PRICING` prices correctly |
| `AGENT_MAX_TOKENS` | `16000` | Per-response output cap |
