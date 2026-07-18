# Roadmap — Agent Loop From Scratch

A CLI agent built on the raw Anthropic SDK (no agent frameworks), implementing a
ReAct-style reason → act → observe loop with native tool calling.

## Phases

- [x] **Phase 0 — Scaffold**: git repo, project layout, dependencies, env template
- [x] **Phase 1 — Cost tracking**: per-turn token usage + dollar cost, session totals
- [x] **Phase 2 — Tools**: `shell`, `read_file`, `write_file`, `web_search` (Tavily) with JSON-Schema definitions and a safe dispatcher
- [x] **Phase 3 — Agent loop**: ReAct loop over the Messages API — native `tool_use` / `tool_result` blocks, conversation state, max 20 iterations per user turn, graceful handling of malformed tool calls
- [x] **Phase 4 — CLI**: interactive REPL with slash commands (`/reset`, `/cost`, `/quit`)
- [x] **Phase 5 — README**: loop architecture explanation + diagram
- [x] **Phase 6 — Verification**: end-to-end smoke test

## Design decisions

| Decision | Choice | Why |
|---|---|---|
| Model | `claude-opus-4-8` (configurable via `AGENT_MODEL`) | Current recommended Opus-tier model; adaptive thinking |
| Loop style | Manual `while stop_reason == "tool_use"` loop | The whole point — no frameworks, no SDK tool-runner helper |
| Web search | Tavily REST API via `requests` | Client-side tool, per spec |
| State | Full message history resent every request (API is stateless) | Simplest correct approach; thinking blocks preserved verbatim |
| Iteration cap | 20 tool-call rounds per user turn | Prevents runaway loops |
| Malformed calls | `tool_result` with `is_error: true`, never crash | Model self-corrects on the next iteration |
