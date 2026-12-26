# Tutorial 01 · Tool dispatch & error recovery

`agent/tools.py` defines two things: `TOOLS` (the JSON-Schema list sent to the
Messages API on every request) and `execute_tool(name, tool_input)` (the single
dispatch function called by the loop).

In this tutorial you will run `execute_tool()` directly — no API key required —
to see how valid calls, unknown tools, wrong parameter types, and non-zero exit
codes are handled.

---

## 1. Run valid and malformed tool calls

Run this snippet from the repository root:

```python
from agent.tools import TOOLS, execute_tool

print("Registered tools:", [t["name"] for t in TOOLS])

out, err = execute_tool("shell", {"command": "echo 'hello from shell' && python3 --version"})
print(f"shell -> is_error={err}\n{out}")

out, err = execute_tool("unknown_tool", {"x": 1})
print(f"unknown -> is_error={err} | {out}")

out, err = execute_tool("read_file", {"path": 123})
print(f"bad_type -> is_error={err} | {out}")

out, err = execute_tool("shell", {"command": "exit 2"})
print(f"nonzero -> is_error={err} | {out}")
```

Output:

```text
Registered tools: ['shell', 'read_file', 'write_file', 'web_search']
shell -> is_error=False
hello from shell
Python 3.11.12

[exit code: 0]
unknown -> is_error=True | Unknown tool: 'unknown_tool'. Available tools: ['read_file', 'shell', 'web_search', 'write_file']
bad_type -> is_error=True | Malformed tool input for read_file: missing or non-string required parameter 'path'
nonzero -> is_error=True | [exit code: 2]
```

## 2. What to notice

- **No exceptions escape `execute_tool()`.** Every failure mode returns
  `(message, True)`, which `AgentLoop._run_tools()` wraps into a `tool_result`
  block with `"is_error": True`.
- **Actionable error messages.** Calling `unknown_tool` tells the model the
  exact list of available tools; passing an integer `path` tells the model
  which required parameter was invalid.
- **Shell exit codes.** `_shell()` captures stdout, stderr, and the exit code,
  and sets `is_error = (proc.returncode != 0)` so the model knows immediately
  when a command failed.
- **Safety limits.** Shell commands time out after `SHELL_TIMEOUT_SECONDS = 60`
  seconds, and all tool outputs are truncated at `MAX_OUTPUT_CHARS = 20_000`
  characters.

---

Next: [Tutorial 02 · Token & cost accounting](cost-tracking.md).
