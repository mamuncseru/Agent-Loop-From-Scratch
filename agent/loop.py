"""The ReAct agent loop, built directly on the Messages API.

One user turn = up to MAX_ITERATIONS API calls. Each iteration the model either
answers (loop ends) or emits tool_use blocks (we execute them and feed
tool_result blocks back). The API is stateless, so `self.messages` carries the
full conversation — including thinking blocks, which must be passed back
verbatim on the same model.
"""

from __future__ import annotations

import os
from typing import Callable

import anthropic

from .tools import TOOLS, execute_tool
from .tracker import CostTracker

MAX_ITERATIONS = 20

DEFAULT_MODEL = "claude-opus-4-8"
DEFAULT_MAX_TOKENS = 16_000

SYSTEM_PROMPT = f"""You are a capable CLI agent running in a terminal on the user's machine.
Current working directory: {os.getcwd()}

You have four tools: shell, read_file, write_file, and web_search. Use them to
actually do the work rather than describing how the user could do it. Prefer
read_file/write_file over shell redirection for file contents. When the answer
depends on current information you don't have, use web_search.

Be direct and concise. Lead with the outcome. When a task is done, summarize
what you did in a sentence or two."""

# Event kinds emitted to the UI callback:
#   text, thinking, tool_call, tool_result, usage, warning
Emit = Callable[[str, str], None]


class AgentLoop:
    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str = DEFAULT_MODEL,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        system_prompt: str = SYSTEM_PROMPT,
    ):
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.system_prompt = system_prompt
        self.tracker = CostTracker(model)
        self.messages: list = []

    def reset(self) -> None:
        """Clear conversation state (session cost totals are kept)."""
        self.messages.clear()

    def run_turn(self, user_input: str, emit: Emit) -> None:
        """Run one full user turn: reason -> act -> observe until the model answers."""
        self.messages.append({"role": "user", "content": user_input})

        for iteration in range(1, MAX_ITERATIONS + 1):
            response = self._call_api()

            call_usage = self.tracker.record(response.usage)
            emit("usage", f"[{iteration}/{MAX_ITERATIONS}] {call_usage.summary()}")

            # Append the full content (thinking + text + tool_use blocks) so the
            # next request carries valid history.
            self.messages.append({"role": "assistant", "content": response.content})
            self._emit_content(response.content, emit)

            if response.stop_reason == "tool_use":
                tool_results = self._run_tools(response.content, emit)
                self.messages.append({"role": "user", "content": tool_results})
                if iteration == MAX_ITERATIONS:
                    # Cap reached with work still pending. The error results we
                    # just appended keep the history valid (every tool_use has a
                    # tool_result); we stop without another API call.
                    emit("warning", f"Iteration cap ({MAX_ITERATIONS}) reached — stopping this turn.")
                    break
                continue

            if response.stop_reason == "pause_turn":
                # Server paused a long turn; re-sending the history resumes it.
                continue

            if response.stop_reason == "refusal":
                detail = ""
                if response.stop_details is not None:
                    detail = f" ({response.stop_details.category}: {response.stop_details.explanation})"
                emit("warning", f"The model refused this request{detail}.")
                break

            if response.stop_reason == "max_tokens":
                emit("warning", "Response hit the max_tokens limit and may be incomplete.")
                break

            break  # end_turn / stop_sequence — the model is done

    def _call_api(self):
        return self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=self.system_prompt,
            thinking={"type": "adaptive", "display": "summarized"},
            tools=TOOLS,
            messages=self.messages,
        )

    def _run_tools(self, content, emit: Emit) -> list[dict]:
        """Execute every tool_use block and build the matching tool_result blocks.

        The API requires exactly one tool_result per tool_use id, all in a
        single user message. Errors become is_error results, never exceptions.
        """
        results = []
        for block in content:
            if block.type != "tool_use":
                continue
            emit("tool_call", f"{block.name}({self._preview(block.input)})")
            output, is_error = execute_tool(block.name, block.input)
            emit("tool_result", ("ERROR: " if is_error else "") + self._preview(output, 300))
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                    "is_error": is_error,
                }
            )
        if not results:
            # stop_reason said tool_use but no tool_use blocks arrived — answer
            # with a plain user nudge so the conversation can proceed.
            return [{"type": "text", "text": "No tool calls were found in your last message. Please continue."}]
        return results

    def _emit_content(self, content, emit: Emit) -> None:
        for block in content:
            if block.type == "thinking" and block.thinking:
                emit("thinking", block.thinking)
            elif block.type == "text" and block.text:
                emit("text", block.text)

    @staticmethod
    def _preview(value, limit: int = 120) -> str:
        text = str(value).replace("\n", " ")
        return text if len(text) <= limit else text[: limit - 3] + "..."
