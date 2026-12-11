"""
REPL stream processor

Stream Agent execution and handle approval interrupts.

The stream loop detects `__interrupt__` events directly from the graph stream
(instead of inferring them afterwards from graph state or a duplicate
invoke() call). This keeps the round-trip robust when a resumed run raises
further interrupts: each interrupt is captured, reviewed, and resumed until
the graph reaches its final state.
"""

import sys
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables.config import RunnableConfig
from langgraph.types import Command

from Financial_Agent.repl.display import StepLogger, AgentDisplay
from Financial_Agent.repl.logging import info, warning, error
from Financial_Agent.repl.interrupt_handler import (
    get_user_decision,
)
from Financial_Agent.utils import (
    load_conversation_history,
    save_conversation_history,
    add_to_history,
)

# Maximum number of approval rounds before the processor gives up.
MAX_REVIEW_TURNS = 20

# Virtual route whose files are regenerable agent output. edit_file calls
# confined to this route are auto-approved in the decision loop below.
_WORKSPACE_ROUTE = "/workspace/"


def _is_workspace_edit_path(file_path: object) -> bool:
    """Whether an edit_file target is confined to the /workspace/ route.

    Only explicit absolute virtual paths under /workspace/ qualify.
    /memories/, /skills/, /tools/, /mcp_servers/ and bare relative paths
    (which resolve against the project root through the default backend)
    are NOT whitelisted and keep human review. Paths containing ".."
    segments are rejected outright to block traversal attempts.
    """
    if not isinstance(file_path, str) or not file_path.strip():
        return False
    normalized = file_path.strip().replace("\\", "/").lower()
    if ".." in normalized.split("/"):
        # Path traversal: never whitelist.
        return False
    # Exact prefix "/workspace/": excludes look-alike routes such as
    # "/workspace_evil/x" and every other virtual route.
    return normalized.startswith(_WORKSPACE_ROUTE)


def process_stream(
    agent: Any,
    input_data: dict[str, Any],
    config: RunnableConfig,
    debug: bool = False,
    conversation_history: list[Any] | None = None,
    optimize: bool = True,
    conversation_name: str | None = None,
    auto_save: bool = True,
) -> tuple[int, list[Any]]:
    """Process Agent execution as a stream and display each step in real time.

    Approval interrupts are detected directly inside the stream event loop.
    When an interrupt occurs, the user reviews the pending tool calls, the
    graph is resumed with ``Command(resume=...)``, and the stream loop runs
    again. Any number of sequential interrupts is handled this way, so a run
    that pauses for approval more than once (e.g. multiple ``web_search``
    calls) still reaches a final answer.

    Args:
        agent: Agent instance.
        input_data: Input data.
        config: Runnable configuration.
        debug: Whether to display debug details, including node execution.
        conversation_history: Conversation history to persist.
        optimize: Whether to reuse the final stream state instead of calling
            invoke() a second time. Defaults to True.
        conversation_name: Conversation name used to determine the history path.
        auto_save: Whether to save history automatically. Defaults to True for
            single-turn chats and False for interactive sessions.

    Returns:
        The number of approval rounds and the updated conversation history.
    """
    turn_count = 0

    # Load conversation history from disk when no history was supplied.
    if conversation_history is None or conversation_history == []:
        conversation_history = load_conversation_history(conversation_name)

    # Extract the user input to add it to the saved history.
    user_content = None
    if isinstance(input_data, dict) and "messages" in input_data:
        messages = input_data["messages"]
        if isinstance(messages, list) and len(messages) > 0:
            last_msg = messages[-1]
            if isinstance(last_msg, tuple) and len(last_msg) >= 2:
                user_content = last_msg[1]
            elif isinstance(last_msg, dict) and "content" in last_msg:
                user_content = last_msg["content"]

    # Add the user message to the history.
    if user_content:
        conversation_history = add_to_history(
            conversation_history, "user", user_content
        )

    # Create the execution logger and display.
    logger = StepLogger()
    display = AgentDisplay(logger)

    # Track the currently active Agent context.
    agent_stack = ["DeepAgent"]

    # Track printed message IDs to avoid duplicate output.
    # Deduplication uses the message's stable LangGraph ID (preserved across
    # checkpoint save/load) instead of the Python object identity: when an
    # approval interrupt is resumed, the paused turn is replayed from the
    # checkpoint and the same AIMessage (with the same ID, but a new object)
    # is re-emitted. Keying on object identity re-printed the whole batch of
    # tool calls after every resume; keying on the message ID skips the
    # replay so only genuinely new output is displayed.
    printed_message_ids = set()

    def _message_key(msg) -> str:
        """Return a stable deduplication key for a message."""
        # Prefer the stable message ID assigned by LangChain/LangGraph;
        # fall back to object identity for messages without an ID.
        msg_id = getattr(msg, "id", None)
        return msg_id if msg_id else id(msg)

    # Get the underlying graph when the Agent exposes one.
    graph = getattr(agent, "graph", agent)

    # Print messages while tracking Agent context changes.
    def print_with_context(msg):
        # Skip messages that were already displayed (e.g. the checkpoint
        # replay of a paused turn after an approval resume).
        msg_key = _message_key(msg)
        if msg_key in printed_message_ids:
            return
        printed_message_ids.add(msg_key)

        # Detect SubAgent responses through calls to the task tool.
        if isinstance(msg, AIMessage):
            # A task call indicates delegation to a SubAgent.
            for tc in msg.tool_calls:
                if tc.get("name") == "task":
                    agent_id = tc.get("args", {}).get("subagent_type", "unknown")
                    # Push the SubAgent onto the context stack.
                    agent_stack.append(agent_id)
                    display.agent_name = agent_id
                    break
        display.print_message(msg)

    while True:
        try:
            if debug:
                # Mark resume rounds explicitly so a replayed turn is not
                # mistaken for a fresh request (only the interrupted tool
                # call is resumed; already-printed messages are skipped).
                is_resume_round = isinstance(input_data, Command)
                print("\n" + "=" * 60)
                if is_resume_round:
                    print("Processing request (resuming after approval)...")
                else:
                    print("Processing request...")
                print("=" * 60)
                sys.stdout.flush()

            # Interrupt payload captured from the stream during this round.
            # It holds a sequence of langgraph Interrupt objects; the first
            # element's value carries the HITL request (action_requests and
            # review_configs).
            interrupt_payload = None

            # Stream directly from graph.stream when available.
            if hasattr(graph, "stream"):
                stream = graph.stream(input_data, config=config, stream_mode="updates")

                for event in stream:
                    # Event format: {"node_name": {"messages": [...], ...}}
                    if isinstance(event, dict):
                        for node_name, state in event.items():
                            # Detect approval interrupts directly in the
                            # stream instead of inferring them afterwards from
                            # the graph state. This keeps the loop robust when
                            # a resumed run raises further interrupts.
                            if node_name == "__interrupt__":
                                # state is a sequence of Interrupt objects.
                                interrupt_payload = (
                                    state
                                    if isinstance(state, (tuple, list))
                                    else (state,)
                                )
                                if debug:
                                    print(
                                        "  [INTERRUPT] Tool approval required; "
                                        "execution paused."
                                    )
                                    sys.stdout.flush()
                                continue

                            if debug:
                                print(f"  [NODE] {node_name}")
                            # Check for tool calls.
                            if isinstance(state, dict):
                                messages = state.get("messages")
                                if messages is not None:
                                    # Normalize messages to a list.
                                    try:
                                        if hasattr(
                                            messages, "__iter__"
                                        ) and not isinstance(messages, str):
                                            msg_list = list(messages)
                                        else:
                                            msg_list = [messages] if messages else []
                                    except TypeError:
                                        msg_list = []

                                    for msg in msg_list:
                                        # Detect Agent context changes.
                                        if isinstance(msg, AIMessage):
                                            for tc in msg.tool_calls:
                                                if tc.get("name") == "task":
                                                    agent_id = tc.get("args").get(
                                                        "subagent_type", "writer-agent"
                                                    )
                                                    if agent_id not in agent_stack:
                                                        print(f"\n{'=' * 60}")
                                                        print(
                                                            f"[SUBAGENT] Entering SubAgent: {agent_id}"
                                                        )
                                                        print(f"{'=' * 60}")
                                                        agent_stack.append(agent_id)
                                                    display.agent_name = agent_id
                                                    break
                                            else:
                                                # No task call; keep the current Agent context.
                                                if len(agent_stack) > 1:
                                                    # Preserve the active SubAgent context.
                                                    display.agent_name = agent_stack[-1]
                                        print_with_context(msg)
                                sys.stdout.flush()
            else:
                stream = agent.stream(input_data, config=config)
                for chunk in stream:
                    if isinstance(chunk, AIMessage):
                        print_with_context(chunk)
                    elif isinstance(chunk, ToolMessage):
                        print_with_context(chunk)
                    sys.stdout.flush()

            if debug:
                print("  [DONE] Stream processing complete...")
                sys.stdout.flush()

            # Non-optimized mode: obtain the result through invoke(). The
            # invoke result may also surface a pending interrupt.
            invoke_result = None
            if interrupt_payload is None and not optimize:
                invoke_result = agent.invoke(input_data, config=config)
                if isinstance(invoke_result, dict) and invoke_result.get("__interrupt__"):
                    interrupt_payload = invoke_result["__interrupt__"]

            # ---- Approval interrupt: build decisions and resume the graph ----
            if interrupt_payload:
                interrupt_value = interrupt_payload[0].value
                if not (
                    isinstance(interrupt_value, dict)
                    and "action_requests" in interrupt_value
                    and "review_configs" in interrupt_value
                ):
                    # Unrecognized interrupt payload; decisions cannot be built.
                    error("Unsupported interrupt payload received. Stopping execution.")
                    print(f"   Payload: {str(interrupt_value)[:150]}")
                    break

                action_requests = interrupt_value["action_requests"]
                review_configs = interrupt_value["review_configs"]

                print()
                warning("Agent execution paused. Tool calls require review.")
                print()

                config_map = {cfg["action_name"]: cfg for cfg in review_configs}

                # In debug mode, display the action requests.
                if debug:
                    print(f"  [DEBUG] Number of action requests: {len(action_requests)}")
                    for i, action in enumerate(action_requests):
                        # Prefer the file path for file tools, else the query.
                        arg_preview = action["args"].get("file_path") or action["args"].get(
                            "query", "N/A"
                        )
                        if isinstance(arg_preview, str):
                            arg_preview = arg_preview[:50]
                        print(f"    [{i}] {action['name']}: {arg_preview}")

                # Check whether a SubAgent is active. The stack is not reset
                # yet, so SubAgent write_file calls can be auto-approved.
                has_active_subagent = len(agent_stack) > 1

                decisions = []
                for idx, action in enumerate(action_requests, 1):
                    review_config = config_map[action["name"]]

                    # Handle write_file calls from SubAgents automatically.
                    if has_active_subagent and action["name"] == "write_file":
                        # Approve the operation and notify the user.
                        info(f"[OK] SubAgent ({agent_stack[-1]}) is calling write_file:")
                        print(
                            f"   [FILE] File path: {action['args'].get('file_path', 'N/A')}"
                        )

                        # Preview the content, truncating long values.
                        content = action["args"].get("content", "")
                        content_preview = (
                            content[:80] + "..." if len(str(content)) > 80 else content
                        )
                        print(f"   [CONTENT] Content preview: {content_preview}")
                        print("   [AUTO] Automatically approved (validated SubAgent operation)\n")

                        # ApproveDecision format expected by the HITL middleware.
                        decisions.append({"type": "approve"})
                        continue

                    # Whitelist: edit_file calls confined to the /workspace/
                    # virtual route are auto-approved. Workspace files are
                    # regenerable agent output, while /memories/, /skills/,
                    # /tools/ and bare relative paths (which resolve against
                    # the project root through the default backend) keep
                    # human review. This balances safety with throughput.
                    if action["name"] == "edit_file" and _is_workspace_edit_path(
                        action["args"].get("file_path", "")
                    ):
                        info("[OK] edit_file target is under /workspace/ (regenerable output):")
                        print(
                            f"   [FILE] File path: {action['args'].get('file_path', 'N/A')}"
                        )

                        # Preview the replacement, truncating long values.
                        old_str = str(action["args"].get("old_string", ""))
                        new_str = str(action["args"].get("new_string", ""))
                        old_preview = old_str[:50] + "..." if len(old_str) > 50 else old_str
                        new_preview = new_str[:50] + "..." if len(new_str) > 50 else new_str
                        print(f"   [EDIT] Replace: {old_preview!r}")
                        print(f"   [WITH]  {new_preview!r}")
                        print("   [AUTO] Automatically approved (workspace whitelist)\n")

                        # ApproveDecision format expected by the HITL middleware.
                        decisions.append({"type": "approve"})
                        continue

                    # Ask the user to review other operations.
                    decision = get_user_decision(
                        action_name=action["name"],
                        action_args=action["args"],
                        allowed_decisions=review_config["allowed_decisions"],
                    )
                    decisions.append(decision)

                print()
                input_data = Command(resume={"decisions": decisions})  # type: ignore
                turn_count += 1

                if turn_count > MAX_REVIEW_TURNS:
                    warning("Maximum review turns reached. Stopping execution.")
                    break

                # Loop again to resume the paused graph. If the resumed run
                # triggers another interrupt, the stream loop above detects
                # it and this round repeats.
                continue

            # ---- Execution completed: extract the assistant response ----
            # The stream finished without interrupts, so the final answer is
            # available. Optimized mode reuses the final stream state instead
            # of processing the request a second time.
            final_messages = None
            if not optimize:
                # Use the invoke() result from the standard path.
                if isinstance(invoke_result, dict):
                    final_messages = invoke_result.get("messages")
            elif hasattr(graph, "get_state"):
                # Use the final stream state to retrieve the response without
                # a duplicate invoke() call.
                try:
                    state = graph.get_state(config)
                    if (
                        state
                        and hasattr(state, "values")
                        and "messages" in state.values
                    ):
                        final_messages = state.values["messages"]
                except Exception:
                    # The graph state is unavailable; skip history extraction.
                    final_messages = None
            else:
                # Fall back to invoke() when the graph has no get_state method.
                try:
                    invoke_result = agent.invoke(input_data, config=config)
                    if isinstance(invoke_result, dict):
                        final_messages = invoke_result.get("messages")
                except Exception:
                    final_messages = None

            # Add the latest assistant response to the history.
            if isinstance(final_messages, list):
                for msg in reversed(final_messages):
                    if isinstance(msg, AIMessage):
                        content = msg.content
                        if isinstance(content, str) and content.strip():
                            conversation_history = add_to_history(
                                conversation_history,
                                "assistant",
                                content,
                            )
                        elif isinstance(content, list):
                            text_parts = [
                                p.get("text", "")
                                for p in content
                                if isinstance(p, dict)
                                and p.get("type") == "text"
                            ]
                            text_content = "\n".join(text_parts)
                            if text_content.strip():
                                conversation_history = add_to_history(
                                    conversation_history,
                                    "assistant",
                                    text_content,
                                )
                        break

            # Reset the Agent context.
            agent_stack = ["DeepAgent"]
            display.agent_name = "DeepAgent"
            break

        except Exception as e:
            error_msg = str(e)
            # Keep the displayed error concise and omit the full traceback.
            error("Execution failed.")
            print(
                f"   Reason: {error_msg[:150]}..."
                if len(error_msg) > 150
                else f"   Reason: {error_msg}"
            )
            print()
            info("The Agent encountered an error. Try rephrasing or simplifying the request.")
            print()
            break

    # Print the execution summary without exporting a log file.
    try:
        logger.print_summary()
    except Exception:
        # Failure to print the summary does not affect the main workflow.
        pass

    # Save conversation history when auto_save is enabled.
    if auto_save:
        try:
            if conversation_history:
                save_conversation_history(conversation_history, conversation_name)
        except Exception as e:
            warning(f"Failed to save conversation history: {str(e)[:50]}...")

    # Close the MCP client to avoid leaking resources.
    try:
        from Financial_Agent.mcp_servers import _close_mcp_sync

        _close_mcp_sync()
    except Exception:
        # Failure to close the MCP client does not affect the main workflow.
        pass

    return turn_count, conversation_history


__all__ = ["process_stream"]
