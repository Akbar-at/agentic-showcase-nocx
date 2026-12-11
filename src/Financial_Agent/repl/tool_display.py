"""
Tool display and formatting utilities

Provide consistent tool descriptions and argument formatting.
"""

from typing import Any


# Tool description mapping. An empty mapping displays the original tool name.
TOOL_DESCRIPTIONS: dict[str, str] = {}


def get_tool_description(tool_name: str) -> str:
    """Return a display description for a tool.

    Args:
        tool_name: Tool name.

    Returns:
        Tool description, or the original tool name when no description is configured.
    """
    return TOOL_DESCRIPTIONS.get(tool_name, tool_name)


def format_tool_args(tool_name: str, args: dict[str, Any]) -> dict[str, str]:
    """Format tool arguments for display.

    Args:
        tool_name: Tool name.
        args: Dictionary of tool arguments.

    Returns:
        Formatted argument dictionary in the form {key: display_value}.
    """
    formatted: dict[str, str] = {}

    if tool_name == "task":
        formatted["description"] = args.get("description", "unknown")
        formatted["agent_id"] = args.get("subagent_type", "") or "writer-agent"

    elif tool_name == "web_search":
        formatted["query"] = args.get("query", "")

    elif tool_name == "database_search":
        formatted["query"] = args.get("query", "")

    elif tool_name == "get_company_profile":
        formatted["company"] = args.get("company_name", "")

    elif tool_name == "fetch_url":
        url = args.get("url", "")
        formatted["url"] = url[:60] + "..." if len(url) > 60 else url

    elif tool_name == "search_deepagents_docs":
        formatted["query"] = args.get("query", "")

    elif tool_name == "search_deepagents_code":
        formatted["query"] = args.get("query", "")

    elif tool_name == "ls":
        formatted["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "read_file":
        formatted["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "write_file":
        path = (
            args.get("path", "")
            or args.get("file_path", "")
            or args.get("path_name", "")
        )
        formatted["path"] = path
        content = args.get("content", "")
        if content:
            if isinstance(content, str):
                content = content[:50] + "..." if len(content) > 50 else content
            else:
                content = (
                    str(content)[:50] + "..."
                    if len(str(content)) > 50
                    else str(content)
                )
            formatted["content"] = content

    elif tool_name == "mkdir":
        formatted["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "glob":
        formatted["pattern"] = args.get("pattern", "")

    else:
        # Generic formatting displays all arguments.
        for key, value in args.items():
            if isinstance(value, str) and len(value) > 100:
                formatted[key] = value[:100] + "..."
            else:
                formatted[key] = str(value)

    return formatted


def get_tool_log_details(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Return details for logging a tool call.

    Args:
        tool_name: Tool name.
        args: Dictionary of tool arguments.

    Returns:
        Dictionary containing the available log details.
    """
    details: dict[str, Any] = {"tool_name": tool_name}

    if tool_name == "task":
        details["agent_id"] = args.get("subagent_type", "") or "writer-agent"
        details["description"] = args.get("description", "unknown")

    elif tool_name == "web_search":
        details["query"] = args.get("query", "")

    elif tool_name == "database_search":
        details["query"] = args.get("query", "")

    elif tool_name == "get_company_profile":
        details["company_name"] = args.get("company_name", "")

    elif tool_name == "fetch_url":
        details["url"] = args.get("url", "")

    elif tool_name == "search_deepagents_docs":
        details["query"] = args.get("query", "")

    elif tool_name == "search_deepagents_code":
        details["query"] = args.get("query", "")

    elif tool_name == "ls":
        details["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "read_file":
        details["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "write_file":
        details["path"] = (
            args.get("path", "")
            or args.get("file_path", "")
            or args.get("path_name", "")
        )
        content = args.get("content", "")
        if content:
            content_preview = (
                content[:100] if isinstance(content, str) else str(content)[:100]
            )
            details["content_preview"] = content_preview

    elif tool_name == "mkdir":
        details["path"] = args.get("path", "") or args.get("file_path", "")

    elif tool_name == "glob":
        details["pattern"] = args.get("pattern", "")

    return details
