# Roadmap

All seven phases of the project are complete. The original plan and design
decisions table live in
[`ROADMAP.md`](https://github.com/mamuncseru/Agent-Loop-From-Scratch/blob/main/ROADMAP.md)
in the repository.

## Phases

| Phase | Milestone | Status |
| --- | --- | --- |
| 0 | **Scaffold** — git repo, project layout, dependencies (`requirements.txt`), `.env.example` | ✅ Done |
| 1 | **Cost tracking** — per-call, per-turn, and per-session token usage + dollar cost (`agent/tracker.py`) | ✅ Done |
| 2 | **Tools** — `shell`, `read_file`, `write_file`, `web_search` (Tavily) with JSON schemas and safe dispatcher (`agent/tools.py`) | ✅ Done |
| 3 | **Agent loop** — ReAct loop over the Messages API with native `tool_use` / `tool_result`, conversation state, 20-iteration cap, and malformed-call recovery (`agent/loop.py`) | ✅ Done |
| 4 | **CLI** — interactive REPL with `/help`, `/reset`, `/cost`, `/quit`, ANSI event rendering, and SDK error handling (`agent/cli.py`) | ✅ Done |
| 5 | **README** — loop architecture explanation, ASCII flow, and Mermaid diagram | ✅ Done |
| 6 | **Verification** — offline tool/tracker checks, mocked loop scenarios, and REPL smoke test | ✅ Done |

## Design decisions

| Decision | Choice | Why |
| --- | --- | --- |
| Model | `claude-opus-4-8` (configurable via `AGENT_MODEL` or `--model`) | Opus-tier default with adaptive thinking enabled |
| Loop style | Manual `for iteration in range(1, MAX_ITERATIONS + 1)` over `stop_reason == "tool_use"` | The whole point — no frameworks, no SDK tool-runner helper |
| Web search | Tavily REST API via `requests` | Simple client-side tool that fails cleanly when `TAVILY_API_KEY` is unset |
| State | Full `self.messages` history resent every request | API is stateless; assistant content (including thinking blocks) preserved verbatim |
| Iteration cap | `MAX_ITERATIONS = 20` per user turn | Prevents runaway loops while keeping history valid on exit |
| Malformed calls | `tool_result` with `is_error: true`, never crash | Model sees the error message and self-corrects on the next iteration |
