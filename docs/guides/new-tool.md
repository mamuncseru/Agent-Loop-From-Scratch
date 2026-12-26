# Adding a new tool

Adding a tool to the agent touches **one file**: `agent/tools.py`. Because
`AgentLoop` imports `TOOLS` and `execute_tool` directly from `agent/tools.py`,
no changes to `loop.py` or `cli.py` are needed.

---

## 1. Add the JSON Schema to `TOOLS`

Append a tool definition dictionary to `TOOLS` in `agent/tools.py`:

```python
{
    "name": "list_dir",
    "description": (
        "List files and subdirectories inside a directory on the local "
        "filesystem, sorted alphabetically."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Directory path to list (defaults to '.').",
            }
        },
        "required": [],
    },
}
```

Write clear descriptions — the model chooses tools solely from `name`,
`description`, and `input_schema`.

## 2. Implement the handler function

Every handler takes `tool_input: dict` and returns `tuple[str, bool]` —
`(content, is_error)`. Use `_require_str()` for required string arguments and
`_truncate()` on any potentially large output:

```python
def _list_dir(tool_input: dict) -> tuple[str, bool]:
    path = tool_input.get("path", ".")
    if not isinstance(path, str) or not path:
        raise ValueError("parameter 'path' must be a non-empty string")
    try:
        entries = sorted(os.listdir(path))
    except OSError as exc:
        return f"Cannot list {path}: {exc}", True
    return _truncate("\n".join(entries) or "(empty directory)"), False
```

Notice that raising `ValueError` or `TypeError` inside a handler is safe:
`execute_tool()` catches both and converts them to
`("Malformed tool input for <name>: ...", True)`. Any other exception is also
caught and returned as `("Tool <name> failed: ...", True)`.

## 3. Register the handler in `_HANDLERS`

Map the exact tool `name` to your handler at the bottom of `agent/tools.py`:

```python
_HANDLERS = {
    "shell": _shell,
    "read_file": _read_file,
    "write_file": _write_file,
    "web_search": _web_search,
    "list_dir": _list_dir,
}
```

## 4. Update the system prompt (optional)

`SYSTEM_PROMPT` in `agent/loop.py` mentions the four built-in tools by name. If
you want the model to prefer your new tool over `shell`, add a sentence to
`SYSTEM_PROMPT` or pass a custom `system_prompt=` to `AgentLoop(...)`.

## 5. Verify offline

Test both valid and malformed calls directly through `execute_tool()`:

```python
from agent.tools import execute_tool

print(execute_tool("list_dir", {"path": "agent"}))
print(execute_tool("list_dir", {"path": 42}))
print(execute_tool("list_dir", {"path": "/does/not/exist"}))
```
