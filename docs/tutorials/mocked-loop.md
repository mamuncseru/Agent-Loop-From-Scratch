# Tutorial 03 · Stepping through the ReAct loop offline

Because `AgentLoop` takes any object with a `.messages.create(...)` method, you
can test the full Reason → Act → Observe loop, tool execution, message history,
and iteration cap completely offline without an API key.

---

## 1. Trace a two-iteration tool-use turn

This script mocks two Messages API responses: the first requests `read_file`
on `requirements.txt` (`stop_reason="tool_use"`), and the second delivers the
final answer (`stop_reason="end_turn"`). `AgentLoop` executes the real
`read_file` tool in between.

```python
from types import SimpleNamespace
from agent.loop import AgentLoop

class MockMessages:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        return next(self._responses)

class MockClient:
    def __init__(self, responses):
        self.messages = MockMessages(responses)

responses = [
    SimpleNamespace(
        stop_reason="tool_use",
        stop_details=None,
        usage=SimpleNamespace(
            input_tokens=850, output_tokens=120,
            cache_creation_input_tokens=0, cache_read_input_tokens=0,
        ),
        content=[
            SimpleNamespace(type="thinking", thinking="Need to inspect requirements.txt first."),
            SimpleNamespace(type="tool_use", id="toolu_01", name="read_file", input={"path": "requirements.txt"}),
        ],
    ),
    SimpleNamespace(
        stop_reason="end_turn",
        stop_details=None,
        usage=SimpleNamespace(
            input_tokens=1_020, output_tokens=95,
            cache_creation_input_tokens=0, cache_read_input_tokens=600,
        ),
        content=[
            SimpleNamespace(type="text", text="The project depends on anthropic, requests, and python-dotenv."),
        ],
    ),
]

client = MockClient(responses)
agent = AgentLoop(client, model="claude-haiku-4-5")

events = []
agent.run_turn("What dependencies does this project use?", lambda kind, text: events.append((kind, text)))
for kind, text in events:
    print(f"[{kind}] {text}")
turn = agent.tracker.end_turn()
print(f"turn:    {turn.summary()}")
print(f"messages stored: {len(agent.messages)} (roles: {[m['role'] for m in agent.messages]})")
```

Output:

```text
[usage] [1/20] in=850 out=120 cost=$0.0014
[thinking] Need to inspect requirements.txt first.
[tool_call] read_file({'path': 'requirements.txt'})
[tool_result] anthropic>=0.90.0 requests>=2.31.0 python-dotenv>=1.0.0 
[usage] [2/20] in=1,020 out=95 cache_read=600 cost=$0.0016
[text] The project depends on anthropic, requests, and python-dotenv.
turn:    in=1,870 out=215 cache_read=600 cost=$0.0030 calls=2
messages stored: 4 (roles: ['user', 'assistant', 'user', 'assistant'])
```

Notice the four entries in `agent.messages`:

1. `user` — the user's prompt
2. `assistant` — the full response content (thinking + `tool_use`)
3. `user` — `[tool_result]` containing the contents of `requirements.txt`
4. `assistant` — the final `text` answer

---

## 2. Verify the 20-iteration safety cap

What happens if a model keeps requesting tools forever? Mock a client that
always returns `stop_reason="tool_use"`:

```python
from types import SimpleNamespace
from agent.loop import AgentLoop, MAX_ITERATIONS

class InfiniteToolClient:
    class _Messages:
        def create(self, **kwargs):
            return SimpleNamespace(
                stop_reason="tool_use",
                stop_details=None,
                usage=SimpleNamespace(
                    input_tokens=100, output_tokens=20,
                    cache_creation_input_tokens=0, cache_read_input_tokens=0,
                ),
                content=[SimpleNamespace(type="tool_use", id="toolu_loop", name="read_file", input={"path": "README.md"})],
            )
    messages = _Messages()

agent = AgentLoop(InfiniteToolClient(), model="claude-haiku-4-5")
warnings = []
agent.run_turn("Keep reading forever", lambda kind, text: warnings.append(text) if kind == "warning" else None)
turn = agent.tracker.end_turn()
print(f"API calls made: {turn.api_calls} (MAX_ITERATIONS={MAX_ITERATIONS})")
print(f"Warnings: {warnings}")
print(f"Last message role: {agent.messages[-1]['role']}, content type: {agent.messages[-1]['content'][0]['type']}")
```

Output:

```text
API calls made: 20 (MAX_ITERATIONS=20)
Warnings: ['Iteration cap (20) reached — stopping this turn.']
Last message role: user, content type: tool_result
```

The loop stops at exactly 20 calls, emits a warning, and leaves `agent.messages`
ending with a `tool_result` user message so the conversation history stays
valid for the next turn.

---

Next: [Tutorial 04 · Running a live CLI session](live-session.md).
