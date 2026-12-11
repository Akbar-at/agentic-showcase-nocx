"""REPL display and logging helpers for Agent execution."""

import json
import sys
import time
import threading
from typing import Any
from datetime import datetime

from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

from Financial_Agent.repl.colors import Colors, Icons, Formatters
from Financial_Agent.repl.tool_display import (
    get_tool_description,
    format_tool_args,
    get_tool_log_details,
)


class LoadingIndicator:
    """Display a small loading indicator while the Agent is working."""

    def __init__(self, message: str = "Working") -> None:
        self.message: str = message
        self.is_running: bool = False
        self.thread: Any = None

    def _spin(self) -> None:
        """Animate the loading indicator."""
        spinner = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        i = 0
        while self.is_running:
            try:
                sys.stdout.write(f"\r{Colors.color(Colors.BRIGHT_CYAN, spinner[i])} {self.message}...")
                sys.stdout.flush()
                i = (i + 1) % len(spinner)
                time.sleep(0.05)
            except Exception:
                # stdout may already be closed while the spinner is stopping.
                break
        # Return to the start of the line and clear it after stopping the spinner.
        sys.stdout.write("\r" + " " * 60 + "\r")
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


def _is_tool_error(msg: Any, content: Any) -> bool:
    """Decide whether a tool result represents a failure.

    Uses structured signals first and a strict text pattern as a fallback:

    1. ``ToolMessage.status == "error"`` — the reliable structured signal.
    2. The first line of the content looks like a short error status line
       (it starts with an error marker or contains one within a short
       leading status line).

    A naive substring search over the whole content is intentionally avoided:
    successful results (for example, a SubAgent report that *mentions* an
    earlier failed retry) would otherwise be misclassified as failures and
    contradict the overall SUCCESS verdict.
    """
    # Structured status takes precedence.
    status = getattr(msg, "status", None)
    if status == "error":
        return True

    # Exception content always indicates a failure.
    if isinstance(content, Exception):
        return True

    # Normalize the content to a single string.
    if isinstance(content, list):
        text_parts = [
            p.get("text", "") for p in content if isinstance(p, dict)
        ]
        text = "\n".join(str(p) for p in text_parts) if text_parts else str(content)
    else:
        text = str(content) if content else ""

    text = text.strip().lower()
    if not text:
        return False

    # Only inspect the first line: tool error returns are short status
    # lines, while reports that merely discuss failures have long or
    # unrelated first lines.
    first_line = text.split("\n", 1)[0].strip()

    error_markers = ("error", "failed", "exception", "traceback", "✗")
    if any(first_line.startswith(marker) for marker in error_markers):
        return True

    # Short status lines such as "Image generation failed. status_code: 400"
    # or "Tool call error: ..." contain a marker near the start.
    if len(first_line) <= 120 and ("error:" in first_line or "failed." in first_line or "failed:" in first_line):
        return True

    return False


class StepLogger:
    """Record a concise log of each execution step."""

    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self.step_counter: int = 0

    def log_step(
        self, step_type: str, content: str, details: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Record one execution step."""
        self.step_counter += 1
        step_record: dict[str, Any] = {
            "step_id": self.step_counter,
            "timestamp": datetime.now().isoformat(),
            "type": step_type,
            "content": content,
            "details": details or {},
        }
        self.steps.append(step_record)
        return step_record

    def print_summary(self) -> None:
        """Print a summary of the execution."""
        # Skip model responses and show only meaningful execution steps.
        important_steps = [s for s in self.steps if s["type"] not in ("Model response",)]
        if not important_steps:
            return

        print()
        print(Formatters.header("Execution Summary"))

        for step in important_steps:
            type_emoji = {
                "User input": Icons.USER,
                "Tool call": Icons.TOOL,
                "Tool result": Icons.SUCCESS,
                "SubAgent call": Icons.AGENT,
                "SubAgent result": Icons.SUCCESS,
                "SubAgent error": Icons.ERROR,
                "Planning": Icons.INFO,
                "Error": Icons.ERROR,
            }.get(step["type"], Icons.INFO)

            content = step["content"][:60] + "..." if len(step["content"]) > 60 else step["content"]
            print(f"  {Colors.color(Colors.BRIGHT_CYAN, type_emoji)} [{step['type']}] {content}")

        # Overall verdict. This must agree with the individual steps above:
        # if any step failed, the run is reported as completed with errors
        # instead of a plain success, so the summary never contradicts the
        # step log.
        error_steps = [
            s for s in important_steps if s["type"] in ("Error", "SubAgent error")
        ]
        print()
        print(f"Total steps: {len(important_steps)}")
        if error_steps:
            verdict = f"Result: COMPLETED WITH ERRORS ({len(error_steps)} failed step(s))"
            print(Colors.color(Colors.BRIGHT_RED, verdict))
        else:
            verdict = "Result: SUCCESS"
            print(Colors.color(Colors.BRIGHT_GREEN, verdict))
        print()

    def export_json(self, filename: str = "repl_execution_log.json") -> str:
        """Export the execution log to a JSON file."""
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(self.steps, f, ensure_ascii=False, indent=2)
        return filename


class AgentDisplay:
    """Format and display Agent progress."""

    def __init__(
        self, logger: StepLogger | None = None, agent_name: str = "AgentResponse"
    ) -> None:
        self.printed_count: int = 0
        self.logger: StepLogger = logger if logger is not None else StepLogger()
        self.agent_name: str = agent_name

    def print_message(self, msg: Any) -> None:
        """Print a message and add it to the execution log."""

        if isinstance(msg, HumanMessage):
            content = str(msg.content)
            print()
            print(Colors.color(Colors.BRIGHT_YELLOW, f"{Icons.USER} You:"))
            print(Colors.color(Colors.BRIGHT_WHITE, content))
            print()
            self.logger.log_step("User input", content[:100], {"content": content})

        elif isinstance(msg, AIMessage):
            content = msg.content
            if isinstance(content, list):
                text_parts = [
                    p.get("text", "")
                    for p in content
                    if isinstance(p, dict) and p.get("type") == "text"
                ]
                content = "\n".join(text_parts)

            # Convert the response content to a string.
            content = str(content) if content else ""

            # Print the Agent response.
            print()
            print(Colors.color(Colors.BRIGHT_GREEN, f"{Icons.AGENT} {self.agent_name}:"))
            print(Formatters.SEPARATOR)
            if content and content.strip():
                print(content)
            print(Formatters.SEPARATOR)
            print()

            self.logger.log_step(
                "Model response",
                content[:100] if content else "[No text content]",
                {"has_tool_calls": len(msg.tool_calls) > 0},
            )

            # Record tool calls.
            if msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "unknown")
                    args = tc.get("args", {})
                    tool_desc = get_tool_description(name)

                    if name == "task":
                        # SubAgent call.
                        formatted = format_tool_args(name, args)
                        agent_id = formatted.get("agent_id", "writer-agent")
                        desc = formatted.get("description", "unknown")

                        print()
                        print(Colors.color(Colors.BRIGHT_CYAN, f"{Icons.AGENT} SubAgent ({agent_id})"))
                        print(Colors.color(Colors.BOLD, f"  Task: {desc}"))
                        log_details = get_tool_log_details(name, args)
                        self.logger.log_step("SubAgent call", desc, log_details)
                    else:
                        # Other tool calls.
                        print()
                        print(Colors.color(Colors.BRIGHT_CYAN, f"{Icons.TOOL} Tool call"))
                        print(Colors.color(Colors.BOLD, f"  {tool_desc}"))
                        formatted = format_tool_args(name, args)
                        for key, value in formatted.items():
                            print(f"   {key}: {value}")

                        log_details = get_tool_log_details(name, args)
                        first_value = formatted.get(list(formatted.keys())[0], "") if formatted else ""
                        self.logger.log_step(
                            "Tool call",
                            f"{name}: {first_value}",
                            log_details,
                        )

        elif isinstance(msg, ToolMessage):
            name = getattr(msg, "name", "unknown")
            content = msg.content

            # Classify the result once with the strict error detector so the
            # displayed status cannot contradict the summary verdict.
            is_error = _is_tool_error(msg, content)

            if name == "task":
                # Get details about the task call.
                # Try to identify the called SubAgent from tool_calls.
                tool_calls = getattr(msg, 'tool_calls', []) or []
                subagent_info = ""
                if tool_calls:
                    for tc in tool_calls:
                        tc_name = tc.get('name', 'unknown') if isinstance(tc, dict) else getattr(tc, 'name', 'unknown')
                        if tc_name and tc_name != 'task':
                            subagent_info = f" (SubAgent: {tc_name})"
                            break

                # Process the task result using the structured classification.
                if isinstance(content, str):
                    if is_error:
                        # Error case.
                        preview = content[:200] if len(content) > 200 else content
                        print(f"{Formatters.error(f'[task] Failed{subagent_info}')}")
                        print(f"   Error details: {preview}")
                        self.logger.log_step(
                            "SubAgent error", "Failed", {"tool_name": "task", "error": preview}
                        )
                    else:
                        # Success case.
                        preview = content[:100] if len(content) > 100 else content
                        print(f"{Formatters.success(f'[task] Completed{subagent_info}')}")
                        if preview.strip():
                            print(f"   Result: {preview}")
                        self.logger.log_step(
                            "SubAgent result", "Completed", {"tool_name": "task", "preview": preview}
                        )
                else:
                    # Handle a non-string result.
                    preview = str(content)[:100]
                    status_word = "Failed" if is_error else "Completed"
                    if is_error:
                        print(f"{Formatters.error(f'[task] {status_word}{subagent_info}')}")
                    else:
                        print(f"{Formatters.success(f'[task] {status_word}{subagent_info}')}")
                    print(f"   Result: {preview}")
                    self.logger.log_step(
                        "SubAgent error" if is_error else "SubAgent result",
                        status_word,
                        {"tool_name": "task", "preview": preview}
                    )

            # ===== Filesystem tool results =====
            # Errors are detected before the per-tool success branches so a
            # failed write or read is never reported as Completed.
            elif is_error:
                error_msg = str(content)
                print(f"{Formatters.error(f'[{name}] Failed')}")
                error_text = error_msg[:100] + "..." if len(error_msg) > 100 else error_msg
                print(f"   Error: {error_text}")
                self.logger.log_step(
                    "Error",
                    f"{name} failed",
                    {"tool_name": name, "error": str(content)[:200]},
                )

            elif name == "write_file":
                print(f"{Formatters.success(f'[{name}] Completed')}")
                self.logger.log_step(
                    "Tool result",
                    "write_file completed",
                    {"tool_name": "write_file", "success": True},
                )

            elif name == "read_file":
                content_str = str(content) if content else ""
                preview = content_str[:100] + ("..." if len(content_str) > 100 else "")
                print(f"{Formatters.success(f'[{name}] Completed')}")
                print(f"   Preview: {preview}")
                self.logger.log_step(
                    "Tool result",
                    "read_file completed",
                    {"tool_name": "read_file", "success": True, "preview": preview},
                )

            elif name == "ls":
                print(f"{Formatters.success(f'[{name}] Completed')}")
                self.logger.log_step(
                    "Tool result",
                    "ls completed",
                    {"tool_name": "ls", "success": True, "result": content},
                )

            elif name == "mkdir":
                print(f"{Formatters.success(f'[{name}] Completed')}")
                print("   Directory created")
                self.logger.log_step(
                    "Tool result", "mkdir completed", {"tool_name": "mkdir", "success": True}
                )

            elif name == "glob":
                print(f"{Formatters.success(f'[{name}] Completed')}")
                self.logger.log_step(
                    "Tool result",
                    "glob completed",
                    {"tool_name": "glob", "success": True, "result": content},
                )

            # Keep successful tool output concise.
            else:
                content_str = str(content) if content else ""
                print(f"{Formatters.success(f'[{name}] Completed')}")
                self.logger.log_step(
                    "Tool result",
                    name,
                    {"tool_name": name, "success": True},
                )


__all__ = ["StepLogger", "AgentDisplay"]
