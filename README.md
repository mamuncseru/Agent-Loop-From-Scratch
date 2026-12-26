# Agent Loop From Scratch

[![Docs](https://img.shields.io/badge/docs-mamuncseru.github.io-6366f1)](https://mamuncseru.github.io/Agent-Loop-From-Scratch/)
![Status](https://img.shields.io/badge/status-complete-22c55e)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)

A CLI agent written in Python on the **raw Anthropic SDK** — no LangChain, no
agent framework, not even the SDK's tool-runner helper. The point is to show
that an "agent" is just a `while` loop around the Messages API with native
tool calling, built in ~580 lines across five modules.

📖 **Documentation:** <https://mamuncseru.github.io/Agent-Loop-From-Scratch/>

## The idea

> Strip away the framework abstractions and an agent is one loop: send the full
> message history and JSON-Schema tool definitions to a stateless Messages API,
> execute any returned `tool_use` blocks, append `tool_result` blocks, and
> repeat until `stop_reason != "tool_use"`.

## Features

- ReAct-style **Reason → Act → Observe** loop with native `tool_use` / `tool_result` blocks and adaptive thinking
- 4 tools: `shell`, `read_file`, `write_file`, `web_search` (Tavily)
- Full conversation state kept client-side (the API is stateless; thinking blocks preserved verbatim)
- Token + dollar cost printed per API call, per turn, and per session (including 1.25× cache writes and 0.10× cache reads)
- Hard cap of **20 loop iterations** per user turn (`MAX_ITERATIONS = 20`)
- Malformed tool calls (unknown tool, bad parameters, timeouts, tool crashes) are returned to the model as `is_error: true` tool results instead of crashing the agent

## Quick start

```bash
git clone https://github.com/mamuncseru/Agent-Loop-From-Scratch.git
cd Agent-Loop-From-Scratch

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env    # add ANTHROPIC_API_KEY and (optional) TAVILY_API_KEY

python -m agent                              # default model: claude-opus-4-8
python -m agent --model claude-haiku-4-5     # cheaper for experiments
```

Inside the REPL: `/help`, `/reset`, `/cost`, `/quit` (or `/exit` / Ctrl+D).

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
| --- | --- |
| **Reason** | The model's thinking + text blocks before a tool call (adaptive thinking is enabled, summarized) |
| **Act** | `tool_use` blocks — the model picks a tool and JSON arguments matching our schemas |
| **Observe** | We execute the tool and return a `tool_result` block keyed by `tool_use_id` |

No `"Thought:/Action:/Observation:"` text parsing — the API gives typed content
blocks, and `stop_reason == "tool_use"` tells us whether to loop.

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

### Cost tracking ([`agent/tracker.py`](agent/tracker.py))

Every response carries a `usage` object. The tracker converts it to dollars
using per-model rates (input, output, cache-write at 1.25×, cache-read at
0.10×) and aggregates at three levels:

```text
[1/20] in=1,200 out=340 cache_write=800 cost=$0.0195            ← per API call
turn:    in=2,650 out=750 cache_write=800 cache_read=1,900 cost=$0.0379 calls=2
session: in=2,650 out=750 cache_write=800 cache_read=1,900 cost=$0.0379 calls=2
```

### Guardrails

- **Iteration cap** — at most 20 API calls per user turn. If the model still
  wants tools on iteration 20, the pending calls still get `tool_result` blocks
  appended (keeping history valid: every `tool_use` has a `tool_result`) and
  the turn stops with a warning.
- **Malformed tool calls** — `execute_tool()` never raises. Unknown tool names,
  missing/wrong-typed parameters, timeouts (60 s for `shell`), and tool crashes
  all come back as `tool_result` blocks with `is_error: true`, so the model
  sees what went wrong and self-corrects on the next iteration.
- **Output truncation** — tool outputs longer than 20,000 characters are
  truncated cleanly (`MAX_OUTPUT_CHARS = 20_000`).
- **Stop reasons** — `refusal` (with `stop_details`) and `max_tokens` are
  surfaced as warnings; `pause_turn` transparently resumes.
- **API errors** — the CLI catches the SDK's typed exceptions
  (`AuthenticationError`, `RateLimitError`, `APIStatusError`,
  `APIConnectionError`) most-specific-first; the SDK itself retries 429/5xx
  with backoff.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | — | Anthropic credentials (or `ANTHROPIC_AUTH_TOKEN` / `ant auth login` profile) |
| `TAVILY_API_KEY` | — | Tavily key; without it `web_search` returns an error result |
| `AGENT_MODEL` | `claude-opus-4-8` | Any model in `tracker.PRICING` prices accurately |
| `AGENT_MAX_TOKENS` | `16000` | Per-response output cap |

## Status

| Phase | State |
| --- | --- |
| 0: Scaffold (layout, dependencies, env template) | ✅ Done |
| 1: Token and dollar-cost tracker (`agent/tracker.py`) | ✅ Done |
| 2: Four tools + safe dispatcher (`agent/tools.py`) | ✅ Done |
| 3: ReAct loop with 20-iteration cap (`agent/loop.py`) | ✅ Done |
| 4: Interactive CLI REPL with slash commands (`agent/cli.py`) | ✅ Done |
| 5: Architecture documentation and diagrams | ✅ Done |
| 6: End-to-end verification (offline tool/tracker checks, mocked loop, REPL smoke test) | ✅ Done |

The full plan and design decisions are in [ROADMAP.md](ROADMAP.md).

## Layout

```text
agent/
├── __init__.py  # package metadata (__version__ = "0.1.0")
├── __main__.py  # python -m agent entry point
├── cli.py       # REPL, slash commands, event rendering, API error handling
├── loop.py      # the ReAct loop (MAX_ITERATIONS = 20, adaptive thinking)
├── tools.py     # tool JSON schemas + safe dispatcher + 4 implementations
└── tracker.py   # per-call, per-turn, and per-session token/cost accounting
docs/            # MkDocs Material documentation site
```

## Documentation site

```bash
pip install -r requirements-docs.txt
mkdocs serve
```

It deploys to GitHub Pages automatically on every push to `main`.
