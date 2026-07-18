"""Tool definitions and execution for the agent.

Four tools: shell, read_file, write_file, web_search (Tavily).

`TOOLS` holds the JSON-Schema definitions sent with every API request.
`execute_tool()` is the single dispatch point the loop calls — it validates the
model-supplied input and returns `(content, is_error)` instead of raising, so a
malformed tool call becomes an error `tool_result` the model can recover from.
"""

from __future__ import annotations

import os
import subprocess

import requests

MAX_OUTPUT_CHARS = 20_000
SHELL_TIMEOUT_SECONDS = 60

TOOLS: list[dict] = [
    {
        "name": "shell",
        "description": (
            "Execute a bash command on the local machine and return its stdout, "
            "stderr, and exit code. Use this for listing files, running programs, "
            "git operations, and anything else a terminal can do. Commands time "
            f"out after {SHELL_TIMEOUT_SECONDS} seconds."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The bash command to run.",
                }
            },
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": (
            "Read a text file from the local filesystem and return its contents. "
            "Use this instead of shell cat/head/tail when you want file contents."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or relative path of the file to read.",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Write text content to a file, creating parent directories as needed. "
            "Overwrites the file if it already exists."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or relative path of the file to write.",
                },
                "content": {
                    "type": "string",
                    "description": "The full text content to write to the file.",
                },
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "web_search",
        "description": (
            "Search the web via the Tavily search API. Call this when the answer "
            "depends on current information (news, prices, versions, docs) not "
            "available locally. Returns titles, URLs, and content snippets."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-10, default 5).",
                },
            },
            "required": ["query"],
        },
    },
]


def execute_tool(name: str, tool_input) -> tuple[str, bool]:
    """Run one tool call. Returns (content, is_error) — never raises.

    Malformed calls (unknown tool, missing/wrong-typed parameters) and runtime
    failures all come back as error text with is_error=True, so the loop can
    hand the problem back to the model as a tool_result.
    """
    handler = _HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool: {name!r}. Available tools: {sorted(_HANDLERS)}", True
    if not isinstance(tool_input, dict):
        return f"Malformed tool input: expected a JSON object, got {type(tool_input).__name__}", True
    try:
        return handler(tool_input)
    except (TypeError, ValueError) as exc:
        return f"Malformed tool input for {name}: {exc}", True
    except Exception as exc:  # tool bugs must not kill the agent loop
        return f"Tool {name} failed: {type(exc).__name__}: {exc}", True


def _require_str(tool_input: dict, key: str) -> str:
    value = tool_input.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"missing or non-string required parameter {key!r}")
    return value


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUTPUT_CHARS:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... [truncated at {MAX_OUTPUT_CHARS} chars]"


def _shell(tool_input: dict) -> tuple[str, bool]:
    command = _require_str(tool_input, "command")
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=SHELL_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return f"Command timed out after {SHELL_TIMEOUT_SECONDS}s: {command}", True
    parts = []
    if proc.stdout:
        parts.append(proc.stdout)
    if proc.stderr:
        parts.append(f"[stderr]\n{proc.stderr}")
    parts.append(f"[exit code: {proc.returncode}]")
    return _truncate("\n".join(parts)), proc.returncode != 0


def _read_file(tool_input: dict) -> tuple[str, bool]:
    path = _require_str(tool_input, "path")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return _truncate(f.read()), False
    except OSError as exc:
        return f"Cannot read {path}: {exc}", True


def _write_file(tool_input: dict) -> tuple[str, bool]:
    path = _require_str(tool_input, "path")
    content = tool_input.get("content")
    if not isinstance(content, str):
        raise ValueError("missing or non-string required parameter 'content'")
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Wrote {len(content)} chars to {path}", False


def _web_search(tool_input: dict) -> tuple[str, bool]:
    query = _require_str(tool_input, "query")
    max_results = tool_input.get("max_results", 5)
    if not isinstance(max_results, int) or not 1 <= max_results <= 10:
        max_results = 5
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return "TAVILY_API_KEY is not set — web_search is unavailable.", True
    try:
        resp = requests.post(
            "https://api.tavily.com/search",
            json={"api_key": api_key, "query": query, "max_results": max_results},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        return f"Tavily search failed: {exc}", True
    results = data.get("results", [])
    if not results:
        return f"No results for query: {query}", False
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.get('title', '(no title)')}\n   {r.get('url', '')}\n   {r.get('content', '')}")
    return _truncate("\n\n".join(lines)), False


_HANDLERS = {
    "shell": _shell,
    "read_file": _read_file,
    "write_file": _write_file,
    "web_search": _web_search,
}
