# Getting Started

This page takes you from a fresh clone to verifying the offline components and
launching the interactive CLI agent.

---

## Requirements

- **Python 3.10 or later** (tested on Python 3.11.12).
- Three dependencies in `requirements.txt`:
  - `anthropic>=0.90.0` — the raw Anthropic Python SDK
  - `requests>=2.31.0` — HTTP client for Tavily `web_search`
  - `python-dotenv>=1.0.0` — loads `.env` automatically on CLI startup
- An Anthropic API key (`ANTHROPIC_API_KEY`, or `ANTHROPIC_AUTH_TOKEN` / an
  `ant auth login` profile) for live sessions.
- Optional: a Tavily API key (`TAVILY_API_KEY`) to enable `web_search`. Without
  it, `web_search` returns a clean `is_error=True` message and all other tools
  continue working normally.

## Install

```bash
git clone https://github.com/mamuncseru/Agent-Loop-From-Scratch.git
cd Agent-Loop-From-Scratch

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

There is no build step. Run the package directly with `python -m agent` from
the repository root.

---

## Step 1: Verify the CLI and offline components

Before adding any API keys, confirm that the package imports cleanly and inspect
the CLI flags:

```bash
python -m agent --help
```

```text
usage: agent [-h] [--model MODEL] [--max-tokens MAX_TOKENS]

A ReAct CLI agent on the raw Anthropic SDK.

options:
  -h, --help            show this help message and exit
  --model MODEL
  --max-tokens MAX_TOKENS
```

You can also run an offline check on the tool dispatcher and cost tracker
without any network calls:

```python
from agent.tools import TOOLS, execute_tool

print("Registered tools:", [t["name"] for t in TOOLS])
out, is_error = execute_tool("shell", {"command": "echo 'hello from shell'"})
print("is_error:", is_error)
print(out)
```

---

## Step 2: Configure credentials

Copy the template and fill in your keys (`.env` is gitignored — never commit
it):

```bash
cp .env.example .env
```

`.env.example` documents all supported environment variables:

```bash
# Copy to .env and fill in your keys (never commit .env)
ANTHROPIC_API_KEY=sk-ant-...
TAVILY_API_KEY=tvly-...

# Optional overrides
# AGENT_MODEL=claude-opus-4-8
# AGENT_MAX_TOKENS=16000
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | — | Anthropic API key (the SDK also checks `ANTHROPIC_AUTH_TOKEN` or `ant auth login`) |
| `TAVILY_API_KEY` | — | Tavily search key; omitting it disables `web_search` gracefully |
| `AGENT_MODEL` | `claude-opus-4-8` | Default model if `--model` is not passed |
| `AGENT_MAX_TOKENS` | `16000` | Per-response output token cap if `--max-tokens` is not passed |

---

## Step 3: Start the interactive REPL

```bash
python -m agent                              # default: claude-opus-4-8
python -m agent --model claude-haiku-4-5     # lower-cost model for experiments
python -m agent --max-tokens 8000            # custom per-call output cap
```

Inside the REPL, four slash commands are available:

| Command | Action |
| --- | --- |
| `/help` | Print the command summary |
| `/reset` | Clear `agent.messages` (conversation history); session cost totals are kept |
| `/cost` | Print cumulative session token counts and dollar cost |
| `/quit` | Exit and print the final session summary (`/exit` and `Ctrl+D` also work) |

---

## What next

- Trace every step of a user turn in the [End-to-End Guide](end-to-end.md).
- Run the offline [Tutorials](tutorials/index.md) to inspect tool dispatch,
  cost tracking, and a mocked ReAct loop.
- Read [Concepts](concepts.md) for the ReAct mapping, message history rules,
  and stop-reason semantics.
