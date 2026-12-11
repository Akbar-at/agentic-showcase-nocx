"""Interactive REPL and single-turn conversation entry points."""

import sys
import time
import threading
from typing import Any
from langchain_core.runnables.config import RunnableConfig

from Financial_Agent.core.agent import setup_agent
from Financial_Agent.repl.processor import process_stream
from Financial_Agent.repl.logging import header
from Financial_Agent.repl.colors import Colors, Icons
from Financial_Agent.utils import has_conversation_history


class LoadingIndicator:
    """Display a loading indicator while the Agent is working."""

    def __init__(self, message: str = "Working") -> None:
        self.message: str = message
        self.is_running: bool = False
        self.thread: Any = None

    def _spin(self) -> None:
        """Animate the loading indicator."""
        spinner = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        tip = "If there is no response for a while, press Enter to refresh or Ctrl+C to interrupt."
        tip_colored = Colors.color(Colors.YELLOW, f"[{tip}]")
        i = 0
        while self.is_running:
            try:
                # Return to the start of the line, clear it, and show the updated message.
                sys.stdout.write(f"\r{Colors.color(Colors.BRIGHT_CYAN, spinner[i])} {self.message}... {tip_colored}")
                sys.stdout.flush()
                i = (i + 1) % len(spinner)
                time.sleep(0.05)
            except Exception:
                # stdout may already be closed while the spinner is stopping.
                break
        # Return to the start of the line and clear it after stopping the spinner.
        sys.stdout.write("\r" + " " * 100 + "\r")
        sys.stdout.flush()

    def start(self) -> None:
        """Start the loading animation."""
        self.is_running = True
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        """Stop the loading animation."""
        self.is_running = False
        if self.thread:
            self.thread.join()

    def __enter__(self) -> "LoadingIndicator":
        """Support use as a context manager."""
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Stop the animation when leaving a context manager."""
        self.stop()


def show_loading(message: str = "Thinking") -> LoadingIndicator:
    """Create a loading indicator.

    Args:
        message: Text to display next to the indicator.

    Returns:
        A ``LoadingIndicator`` instance.

    Usage:
        with show_loading("Working"):
            # Your code goes here.
            pass
    """
    return LoadingIndicator(message)


def run_single_chat(
    prompt: str, debug: bool = False, conversation_name: str | None = None
) -> None:
    """Run a single-turn Agent conversation.

    Args:
        prompt: User prompt.
        debug: Whether to show debug details.
        conversation_name: Optional name used to isolate conversation history.
    """
    header("Agent Single Turn")
    print(f"Prompt: {prompt}")
    if conversation_name:
        print(f"Conversation: {conversation_name}")
    print()

    agent = setup_agent(conversation_name=conversation_name)
    config: RunnableConfig = {
        "configurable": {"thread_id": f"single-chat-{conversation_name or 'default'}"}
    }

    input_data = {"messages": [("user", prompt)]}
    process_stream(
        agent, input_data, config, debug=debug, conversation_name=conversation_name
    )


def run_interactive_mode(
    debug: bool = False, conversation_name: str | None = None
) -> None:
    """Run the Agent in interactive REPL mode for multi-turn conversations.

    Args:
        debug: Whether to show debug details such as node execution.
        conversation_name: Optional name used to isolate conversation history.
    """
    # Initialize the Agent first. This may emit setup logs.
    agent = setup_agent(conversation_name=conversation_name)

    # Then print the header and usage information.
    from Financial_Agent.config import Config

    header("Agent Interactive Mode" + (" (DEBUG)" if debug else ""))

    # Show the conversation history path, preferably relative to the working directory.
    import os
    history_file = Config.get_conversation_history_file(conversation_name)
    try:
        # Convert the path to a relative path.
        rel_path = os.path.relpath(history_file, start=os.getcwd())
        print(f"{Colors.color(Colors.BRIGHT_WHITE, 'Conversation history:')} {rel_path}")
    except ValueError:
        # Fall back to the absolute path if a relative path cannot be calculated.
        print(f"{Colors.color(Colors.BRIGHT_WHITE, 'Conversation history:')} {history_file}")

    print()
    print(f"{Colors.color(Colors.BRIGHT_YELLOW, 'Tip:')} Type {Colors.color(Colors.BRIGHT_WHITE, 'exit/quit')} to exit or {Colors.color(Colors.BRIGHT_WHITE, 'help')} for help.")
    if debug:
        print(f"         Type {Colors.color(Colors.BRIGHT_WHITE, 'node')} to toggle node details.")
    if conversation_name:
        print(f"Conversation: {conversation_name}")
    print()

    # Show a tip on the first run.
    if not has_conversation_history(conversation_name):
        print(f"{Colors.color(Colors.BRIGHT_CYAN, Icons.INFO)} {Colors.color(Colors.BRIGHT_WHITE, 'Tip:')} Ask the Agent about its capabilities, tools, and skills to inspect its current setup.")
        print()

    config: RunnableConfig = {
        "configurable": {"thread_id": f"interactive-{conversation_name or 'default'}"}
    }
    show_debug = debug
    conversation_history = []  # The Agent's memory configuration loads the saved history.

    print()

    while True:
        try:
            user_input = input(f"{Colors.color(Colors.BRIGHT_YELLOW, 'You:')} ").strip()

            if user_input.lower() in ["exit", "quit", "q"]:
                # Save the conversation history before exiting.
                if conversation_history:
                    from Financial_Agent.utils import save_conversation_history

                    try:
                        save_conversation_history(
                            conversation_history, conversation_name
                        )
                        print(f"{Colors.color(Colors.BRIGHT_GREEN, '✓')} Conversation history saved.")
                    except Exception as e:
                        print(f"{Colors.color(Colors.BRIGHT_YELLOW, '⚠')} Could not save conversation history: {str(e)[:50]}...")
                print(f"{Colors.color(Colors.BRIGHT_WHITE, 'Goodbye!')}")
                break

            if user_input.lower() == "help":
                print()
                print(f"{Colors.color(Colors.BRIGHT_CYAN, 'Available commands:')}")
                print(f"  {Colors.color(Colors.BRIGHT_WHITE, 'help')}          - Show this help message")
                print(f"  {Colors.color(Colors.BRIGHT_WHITE, 'exit/quit/q')}   - Exit interactive mode")
                print(f"  {Colors.color(Colors.BRIGHT_WHITE, 'node')}          - Toggle node details (debug mode)")
                print()
                print(f"{Colors.color(Colors.BRIGHT_CYAN, 'Keyboard shortcuts:')}")
                print(f"  {Colors.color(Colors.BRIGHT_WHITE, 'Up/Down arrows')} - Browse input history")
                print(f"  {Colors.color(Colors.BRIGHT_WHITE, 'Ctrl+C')}         - Cancel the current input")
                print()
                continue

            if user_input.lower() == "node":
                show_debug = not show_debug
                print(f"{Colors.color(Colors.BRIGHT_WHITE, 'Node details:')} {'On' if show_debug else 'Off'}")
                continue

            if not user_input:
                continue

            print()

            input_data = {"messages": [("user", user_input)]}

            # Disable automatic saves during the session and save once on exit.
            with show_loading("Thinking"):
                turn_count, conversation_history = process_stream(
                    agent,
                    input_data,
                    config,
                    debug=show_debug,
                    conversation_history=conversation_history,
                    conversation_name=conversation_name,
                    auto_save=False,
                )

            print()

        except KeyboardInterrupt:
            # Save history when Ctrl+C interrupts the current turn.
            if conversation_history:
                from Financial_Agent.utils import save_conversation_history

                try:
                    save_conversation_history(conversation_history, conversation_name)
                    print(f"{Colors.color(Colors.BRIGHT_GREEN, '✓')} Conversation history saved.")
                except Exception as e:
                    print(f"{Colors.color(Colors.BRIGHT_YELLOW, '⚠')} Could not save conversation history: {str(e)[:50]}...")
            print(f"\n{Colors.color(Colors.BRIGHT_WHITE, 'Interrupted')}")
            continue
        except EOFError:
            print(f"\n{Colors.color(Colors.BRIGHT_WHITE, 'Goodbye!')}")
            break


__all__ = ["run_interactive_mode", "run_single_chat"]
