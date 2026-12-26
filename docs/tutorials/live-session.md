# Tutorial 04 · Running a live CLI session

This walkthrough requires an `ANTHROPIC_API_KEY` (and optionally a
`TAVILY_API_KEY` if you want `web_search` enabled).

---

## 1. Set your credentials

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY (and optionally TAVILY_API_KEY)
```

`agent/cli.py` calls `load_dotenv()` on startup, so `.env` in the repository
root is picked up automatically.

## 2. Launch the REPL

Start with the default model (`claude-opus-4-8`) or pick a lower-cost model for
experiments:

```bash
python -m agent --model claude-haiku-4-5
```

You will see the startup banner and prompt:

```text
agent-loop-from-scratch — model: claude-haiku-4-5
Type /help for commands.

you>
```

## 3. Reading the terminal output

During a turn, `emit()` in `agent/cli.py` formats each event kind with a
distinct prefix and ANSI colour:

| Prefix | Event kind | Meaning |
| --- | --- | --- |
| `[k/20] in=... out=... cost=$...` | `usage` | Token count and dollar cost for iteration `k` |
| `~ ...` | `thinking` | Summarized adaptive thinking from the model |
| `-> tool_name({...})` | `tool_call` | Tool invocation preview (truncated to 120 chars) |
| `<- ...` | `tool_result` | Tool output preview (truncated to 300 chars; red if `ERROR:`) |
| `! ...` | `warning` | Iteration cap, refusal, or `max_tokens` warning |
| *(plain paragraph)* | `text` | Assistant response text |

At the end of every turn that made at least one API call, the REPL prints both
the turn total and the cumulative session total:

```text
turn:    in=... out=... cost=$... calls=...
session: in=... out=... cost=$... calls=...
```

## 4. Useful prompts to try

- **Local inspection (`read_file` + `shell`)**:
  `Summarize the five files in agent/ and count their lines.`
- **File editing (`write_file`)**:
  `Create a scratch file notes.txt with three bullet points about this repo.`
- **Web search (`web_search`, requires `TAVILY_API_KEY`)**:
  `Search for the latest Python 3.13 release notes and summarize the highlights.`

## 5. Managing a session

- Run `/cost` at any time to check cumulative session usage.
- Run `/reset` when switching topics to clear `agent.messages` (preventing
  earlier context from inflating input tokens on new tasks; session cost totals
  are kept).
- Press `Ctrl+C` during a slow turn to abort it; run `/reset` afterwards if the
  conversation was interrupted mid-tool-call.
- Type `/quit`, `/exit`, or press `Ctrl+D` to exit and print the final session
  total.
