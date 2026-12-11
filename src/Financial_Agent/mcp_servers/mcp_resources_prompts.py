"""Dynamically retrieve MCP resources and prompts for the system prompt."""

from typing import Any, List, Dict, Tuple
import logging

from Financial_Agent.mcp_servers.manager import (
    _mcp_manager,
    MCPResourceInfo,
    MCPPromptInfo,
    _get_mcp_resources_info_sync,
    _get_mcp_prompts_info_sync,
)

logger = logging.getLogger(__name__)


def get_mcp_resources_info() -> List[MCPResourceInfo]:
    """Get metadata for all MCP resources without loading their contents.

    Returns:
        A list of resource metadata records.
    """
    return _get_mcp_resources_info_sync()


def get_mcp_prompts_info() -> List[MCPPromptInfo]:
    """Get all MCP prompts, including their content and descriptions.

    Returns:
        A list of prompt metadata records.
    """
    return _get_mcp_prompts_info_sync()


def get_mcp_resources_info_for_prompt() -> str:
    """Format MCP resource information for the system prompt.

    Returns:
        Formatted resource descriptions.
    """
    resources = get_mcp_resources_info()
    if not resources:
        return "No MCP resources are available."

    lines = []
    for r in resources:
        lines.append(f"- **{r.uri}**: {r.description}")
    return "\n".join(lines)


def get_mcp_prompts_info_for_prompt() -> str:
    """Format MCP prompts for the system prompt.

    Returns:
        Formatted prompt descriptions and content.
    """
    prompts = get_mcp_prompts_info()
    if not prompts:
        return "No MCP prompts are available."

    lines = []
    for p in prompts:
        lines.append(f"### {p.name}")
        lines.append(f"{p.description}")
        if p.arguments:
            arg_names = ", ".join(a.get("name", "") for a in p.arguments if a.get("name"))
            if arg_names:
                lines.append(f"Arguments: {arg_names}")
        if p.content:
            lines.append("")
            lines.append("```")
            lines.append(p.content)
            lines.append("```")
        lines.append("")  # Separate prompt entries with a blank line.

    return "\n".join(lines)


def parse_tool_name(tool_name: str, server_names: set) -> Tuple[str, str]:
    """
    Parse the server name and original tool name from a tool name.
    
    Tool names use the ``server_toolname`` format because ``tool_name_prefix=True``.
    
    Args:
        tool_name: The fully prefixed tool name.
        server_names: Names of configured servers.
    
    Returns:
        A tuple containing the server name and original tool name.
    """
    # Handle None or an empty string.
    if not tool_name:
        return "unknown_server", tool_name or ""
    
    # Return names without a server prefix unchanged.
    if "_" not in tool_name:
        return "unknown_server", tool_name
    
    # Split the tool name into parts.
    parts = tool_name.split("_")
    
    # Match the longest configured server-name prefix.
    for i in range(len(parts) - 1, 0, -1):
        potential_server = "_".join(parts[:i])
        if potential_server in server_names:
            actual_tool = "_".join(parts[i:])
            return potential_server, actual_tool
    
    # Some server names contain hyphens that may be normalized to underscores.
    normalized_tool_name = tool_name.replace("-", "_")
    if normalized_tool_name != tool_name:
        return parse_tool_name(normalized_tool_name, server_names)
    
    # If exact matching failed, find the longest normalized prefix.
    best_match = ""
    best_match_len = 0
    for server in server_names:
        # Normalize the server name to underscore format.
        normalized_server = server.replace("-", "_")
        if tool_name.startswith(normalized_server + "_"):
            if len(normalized_server) > best_match_len:
                best_match = server
                best_match_len = len(normalized_server)
    
    if best_match:
        actual_tool = tool_name[len(best_match.replace("-", "_")) + 1:]
        return best_match, actual_tool
    
    # Return an explicit fallback when no configured server matches.
    return "unknown_server", tool_name


def get_mcp_tools_info_for_prompt() -> str:
    """Format MCP tool descriptions for the system prompt.

    Returns:
        Formatted tool descriptions.
    """
    try:
        from Financial_Agent.tools.mcp_tools import MCP_TOOLS
    except ImportError:
        return "No MCP tools are available."
    
    try:
        tools = list(MCP_TOOLS)
    except Exception as e:
        logger.warning(f"Could not retrieve MCP tools: {e}")
        return "No MCP tools are available."

    if not tools:
        return "No MCP tools are available."

    # Get the configured server names.
    try:
        from Financial_Agent.mcp_servers.mcp import MCP_SERVERS_CONFIG
        server_names = set(MCP_SERVERS_CONFIG.keys())
    except ImportError:
        server_names = set()

    # Group tools by server.
    server_tools: Dict[str, List[Tuple[str, str]]] = {}
    
    for tool in tools:
        tool_name = tool.name
        description = tool.description or ""
        
        # Parse the prefixed tool name.
        server, actual_name = parse_tool_name(tool_name, server_names)
        
        # Add the tool to its server group.
        if server not in server_tools:
            server_tools[server] = []
        server_tools[server].append((actual_name, description))

    # Format the output.
    lines = []
    lines.append("### Available MCP Tools")
    lines.append("")
    lines.append("**Usage**")
    lines.append("1. The tool-name prefix identifies its server, such as `yahoo_finance_`.")
    lines.append("2. Call the tool using its full name, including the prefix.")
    lines.append("")
    
    # Sort by server name.
    for server in sorted(server_tools.keys()):
        lines.append(f"#### {server}")
        lines.append("")
        # Sort by tool name.
        for tool_name, desc in sorted(server_tools[server]):
            if desc:
                lines.append(f"- **{tool_name}**: {desc}")
            else:
                lines.append(f"- **{tool_name}**")
        lines.append("")

    # Return a fallback if no tools were found.
    if len(lines) <= 4:  # Only the heading and usage notes were added.
        return "No MCP tools are available."

    return "\n".join(lines)



def get_mcp_all_info_for_prompt() -> str:
    """Build a combined description of all MCP information for the system prompt.

    Returns:
        A formatted overview of MCP servers, tools, resources, and prompts.
    """
    try:
        from Financial_Agent.mcp_servers import MCP_SERVERS_CONFIG
    except ImportError:
        MCP_SERVERS_CONFIG = {}

    lines = []

    # 1. Configured servers.
    lines.append("## MCP Server Overview")
    lines.append("")
    lines.append("### Configured Servers")
    lines.append("")
    
    if not MCP_SERVERS_CONFIG:
        lines.append("No MCP servers are configured.")
    else:
        for server_name, config in MCP_SERVERS_CONFIG.items():
            cmd = config.get("command", "unknown")
            args = config.get("args", [])
            if isinstance(args, list):
                args_str = " ".join(args)
            else:
                args_str = str(args)
            lines.append(f"- **{server_name}**: `{cmd} {args_str}`")
    
    lines.append("")

    # 2. Tool information.
    tools_info = get_mcp_tools_info_for_prompt()
    if tools_info and "No MCP tools are available." not in tools_info:
        lines.append(tools_info)
    else:
        lines.append("### MCP Tools")
        lines.append("")
        lines.append("No tools are currently available.")

    lines.append("")

    # 3. Resource information.
    resources_info = get_mcp_resources_info_for_prompt()
    if resources_info and "No MCP resources are available." not in resources_info:
        lines.append("### MCP Resources")
        lines.append("")
        lines.append(resources_info)
    else:
        lines.append("### MCP Resources")
        lines.append("")
        lines.append("No resources are currently available.")

    lines.append("")

    # 4. Prompt information.
    prompts_info = get_mcp_prompts_info_for_prompt()
    if prompts_info and "No MCP prompts are available." not in prompts_info:
        lines.append("### MCP Prompts")
        lines.append("")
        lines.append(prompts_info)
    else:
        lines.append("### MCP Prompts")
        lines.append("")
        lines.append("No prompts are currently available.")

    return "\n".join(lines)

# Provide a compact summary for convenience.
def get_mcp_summary_for_prompt() -> str:
    """
    Generate a concise MCP summary.
    
    Returns:
        A compact description of the configured MCP servers.
    """
    try:
        from Financial_Agent.mcp_servers import MCP_SERVERS_CONFIG
        from Financial_Agent.tools.mcp_tools import MCP_TOOLS
    except ImportError:
        return "MCP servers are not configured."
    
    server_count = len(MCP_SERVERS_CONFIG)
    tool_count = len(list(MCP_TOOLS)) if MCP_TOOLS else 0
    
    lines = []
    lines.append(f"**MCP status**: {server_count} server(s) configured, {tool_count} tool(s) loaded")
    lines.append("")
    
    if server_count > 0:
        lines.append("**Available servers**")
        for name in MCP_SERVERS_CONFIG.keys():
            lines.append(f"- {name}")
    
    return "\n".join(lines)

# Export the public helpers.
__all__ = [
    "get_mcp_resources_info",
    "get_mcp_prompts_info",
    "get_mcp_resources_info_for_prompt",
    "get_mcp_prompts_info_for_prompt",
    "get_mcp_tools_info_for_prompt",
    "get_mcp_all_info_for_prompt",
    "get_mcp_summary_for_prompt",
    "parse_tool_name",
]
