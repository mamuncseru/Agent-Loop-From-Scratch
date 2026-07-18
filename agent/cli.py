"""Interactive REPL for the agent."""

from __future__ import annotations

import argparse
import os
import sys

import anthropic
from dotenv import load_dotenv

from .loop import DEFAULT_MAX_TOKENS, DEFAULT_MODEL, AgentLoop

DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
YELLOW = "\033[33m"
GREEN = "\033[32m"
RED = "\033[31m"
RESET = "\033[0m"

HELP = """Commands:
  /help   show this help
  /reset  clear conversation history (session cost totals are kept)
  /cost   show session token/cost totals
  /quit   exit (also /exit or Ctrl+D)
Anything else is sent to the agent."""


def emit(kind: str, text: str) -> None:
    """Render one loop event. Kinds: text, thinking, tool_call, tool_result, usage, warning."""
    if kind == "text":
        print(f"\n{text}")
    elif kind == "thinking":
        print(f"{DIM}~ {text}{RESET}")
    elif kind == "tool_call":
        print(f"{CYAN}-> {text}{RESET}")
    elif kind == "tool_result":
        color = RED if text.startswith("ERROR:") else DIM
        print(f"{color}<- {text}{RESET}")
    elif kind == "usage":
        print(f"{DIM}{text}{RESET}")
    elif kind == "warning":
        print(f"{YELLOW}! {text}{RESET}")


def run_repl(agent: AgentLoop) -> None:
    print(f"{BOLD}agent-loop-from-scratch{RESET} — model: {agent.model}")
    print(f"{DIM}Type /help for commands.{RESET}")

    while True:
        try:
            user_input = input(f"\n{GREEN}you>{RESET} ").strip()
        except EOFError:
            break
        except KeyboardInterrupt:
            print("\n(interrupted — /quit to exit)")
            continue

        if not user_input:
            continue
        if user_input in ("/quit", "/exit"):
            break
        if user_input == "/help":
            print(HELP)
            continue
        if user_input == "/reset":
            agent.reset()
            print("Conversation cleared.")
            continue
        if user_input == "/cost":
            print(f"session: {agent.tracker.session.summary()}")
            continue

        try:
            agent.run_turn(user_input, emit)
        except anthropic.AuthenticationError:
            print(f"{RED}Invalid or missing API key. Set ANTHROPIC_API_KEY (see .env.example).{RESET}")
        except anthropic.RateLimitError as exc:
            retry_after = exc.response.headers.get("retry-after", "?")
            print(f"{RED}Rate limited — retry after {retry_after}s.{RESET}")
        except anthropic.APIStatusError as exc:
            print(f"{RED}API error {exc.status_code}: {exc.message}{RESET}")
        except anthropic.APIConnectionError:
            print(f"{RED}Network error — check your connection and retry.{RESET}")
        except KeyboardInterrupt:
            print(f"\n{YELLOW}! Turn aborted. History may end mid-task; /reset if the model gets confused.{RESET}")
        finally:
            turn = agent.tracker.end_turn()
            if turn.api_calls:
                print(f"\n{DIM}turn:    {turn.summary()}{RESET}")
                print(f"{DIM}session: {agent.tracker.session.summary()}{RESET}")

    print(f"\nsession total: {agent.tracker.session.summary()}")


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="agent", description="A ReAct CLI agent on the raw Anthropic SDK.")
    parser.add_argument("--model", default=os.environ.get("AGENT_MODEL", DEFAULT_MODEL))
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=int(os.environ.get("AGENT_MAX_TOKENS", DEFAULT_MAX_TOKENS)),
    )
    args = parser.parse_args()

    # The SDK also resolves credentials from ANTHROPIC_AUTH_TOKEN or an
    # `ant auth login` profile, so a missing ANTHROPIC_API_KEY is only a warning.
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print(f"{YELLOW}ANTHROPIC_API_KEY not set — relying on other credential sources if any.{RESET}")

    client = anthropic.Anthropic()
    agent = AgentLoop(client, model=args.model, max_tokens=args.max_tokens)
    run_repl(agent)
    return 0


if __name__ == "__main__":
    sys.exit(main())
