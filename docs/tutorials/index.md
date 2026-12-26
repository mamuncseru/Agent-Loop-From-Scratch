# Tutorials

Four short walkthroughs covering every layer of the agent. Tutorials 01–03 run
completely offline with no API keys. Tutorial 04 runs a live interactive REPL
session against the Anthropic Messages API.

| # | Tutorial | What you will run | Needs | Time |
| --- | --- | --- | --- | --- |
| 01 | [Tool dispatch & error recovery](tool-dispatch.md) | Inspect `TOOLS` schemas and call `execute_tool()` on valid and malformed inputs | Offline | 5 min |
| 02 | [Token & cost accounting](cost-tracking.md) | Drive `CostTracker` across calls, cache reads/writes, and turns | Offline | 5 min |
| 03 | [Stepping through the ReAct loop offline](mocked-loop.md) | Run `AgentLoop` with a mock client and test the 20-iteration safety cap | Offline | 10 min |
| 04 | [Running a live CLI session](live-session.md) | Launch `python -m agent`, switch models, and use slash commands | API key | 10 min |

All Python snippets assume you are at the repository root with your virtual
environment activated (`source .venv/bin/activate`).
