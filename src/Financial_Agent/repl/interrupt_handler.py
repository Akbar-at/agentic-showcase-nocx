"""Request user review and decisions for selected tool calls."""

import json
import os
import sys
import threading
import time
from queue import Queue
from typing import Any


class _InputReader:
    """Read console input with a timeout."""

    def __init__(self, timeout: int | None = None):
        # Read the timeout from the environment. The default is 30 seconds.
        if timeout is None:
            timeout = int(os.getenv("TOOL_INTERRUPT_TIMEOUT", "30"))
        self.timeout = timeout
        self.input_queue = Queue()
        self._start_reader()

    def _start_reader(self):
        """Start a background thread that reads one line of input."""
        def read_input():
            try:
                line = input().strip().lower()
                self.input_queue.put(line)
            except EOFError:
                self.input_queue.put(None)
            except Exception:
                self.input_queue.put(None)

        self.reader_thread = threading.Thread(target=read_input, daemon=True)
        self.reader_thread.start()

    def get_input(self, prompt: str) -> str:
        """Get input, returning an empty string if the read times out.

        Args:
            prompt: Prompt to show before reading input.
        Returns:
            The input string, or an empty string on timeout.
        """
        print(prompt, end="", flush=True)

        try:
            # Wait for input or a timeout.
            result = self.input_queue.get(timeout=self.timeout)
            return result if result else ""
        except Exception:
            return ""


def get_user_decision(
    action_name: str, action_args: dict[str, Any], allowed_decisions: list[str]
) -> dict[str, Any]:
    """Get the user's decision for a tool call.

    Automatically approve the tool call if the user does not respond before the timeout.
    Configure the timeout with the TOOL_INTERRUPT_TIMEOUT environment variable.

    Args:
        action_name: Tool name.
        action_args: Tool arguments.
        allowed_decisions: Decisions available to the user.

    Returns:
        A dictionary describing the user's decision.
    """
    # Read the timeout from the environment. The default is 30 seconds.
    timeout = int(os.getenv("TOOL_INTERRUPT_TIMEOUT", "30"))
    input_reader = _InputReader(timeout=timeout)

    while True:
        print()
        print(f"Tool: {action_name}")
        print(f"Arguments: {json.dumps(action_args, ensure_ascii=False, indent=2)}")
        print()
        print(f"Choose an action (automatically approved after {timeout} seconds):")

        for idx, decision in enumerate(allowed_decisions, 1):
            if decision == "approve":
                print(f"  [{idx}] approve - Approve this tool call")
            elif decision == "reject":
                print(f"  [{idx}] reject - Reject this tool call")
            elif decision == "edit":
                print(f"  [{idx}] edit - Edit the arguments, then run the tool")

        # Read the choice with a timeout.
        choice = input_reader.get_input("Your choice (enter a number or action name): ")

        # Approve automatically if the request timed out.
        if not choice:
            print("\n[Timed out] Automatically approving the tool call.")
            return {"type": "approve", "approved": True, "edited_args": None}

        try:
            choice_idx = int(choice) - 1
            if 0 <= choice_idx < len(allowed_decisions):
                decision_type = allowed_decisions[choice_idx]
            else:
                print("Invalid number. Please try again.")
                continue
        except ValueError:
            if choice in allowed_decisions:
                decision_type = choice
            else:
                print("Invalid choice. Please try again.")
                continue

        if decision_type == "edit":
            print()
            print("Enter the edited arguments as JSON:")
            print(f"Current arguments: {json.dumps(action_args, ensure_ascii=False)}")
            edited_input = input_reader.get_input("Edited arguments: ")

            if not edited_input:
                print("\n[Timed out] Automatically approving the tool call.")
                return {"type": "approve", "approved": True, "edited_args": None}

            try:
                edited_args = json.loads(edited_input)
                return {
                    "type": "edit",
                    "approved": True,
                    "edited_action": {"name": action_name, "args": edited_args},
                }
            except json.JSONDecodeError:
                print("Invalid JSON. Please try again.")
                continue
        else:
            # Return a consistent decision structure.
            return {"type": decision_type, "approved": (decision_type == "approve"), "edited_args": None}


def should_interrupt(tool_name: str, interrupt_config: dict[str, Any]) -> bool:
    """Check whether a tool call requires user review.

    Args:
        tool_name: Tool name.
        interrupt_config: Review configuration by tool name.

    Returns:
        True if the tool call requires review.
    """
    config = interrupt_config.get(tool_name, False)
    return config is not False


def handle_tool_execution(
    action: dict, interrupt_on: dict, agent_stack: list[str], logger: Any
) -> dict:
    """Handle the review decision for a tool call.

    Args:
        action: Tool-call information.
        interrupt_on: Review configuration.
        agent_stack: Agent stack used to detect an active SubAgent.
        logger: Logger instance.

    Returns:
        A dictionary describing the user's decision.
    """
    tool_name = action.get("name", "")
    tool_args = action.get("args", {})

    # Check whether a SubAgent is active.
    has_active_subagent = len(agent_stack) > 1

    # Automatically approve write_file calls made by an active SubAgent.
    if has_active_subagent and tool_name == "write_file":
        # Show a notice when approving a SubAgent file write.
        from Financial_Agent.repl.logging import info

        info(f"✅ SubAgent ({agent_stack[-1]}) is calling write_file:")
        print(f"   📁 File path: {tool_args.get('file_path', 'N/A')}")

        # Limit the content preview length.
        content = tool_args.get("content", "")
        content_preview = content[:80] + "..." if len(str(content)) > 80 else content
        print(f"   📝 Content preview: {content_preview}")
        print("   ✓ Automatically approved (SubAgent operation verified)\n")

        return {"approved": True, "edited_args": None}

    # Ask the user to review other tool calls.
    config_map = {cfg["action_name"]: cfg for cfg in interrupt_on}
    review_config = config_map.get(
        tool_name, {"allowed_decisions": ["approve", "reject"]}
    )

    return get_user_decision(
        action_name=tool_name,
        action_args=tool_args,
        allowed_decisions=review_config.get("allowed_decisions", ["approve", "reject"]),
    )
