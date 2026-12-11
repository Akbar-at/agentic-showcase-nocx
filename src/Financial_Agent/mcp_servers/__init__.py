"""Public imports for MCP integration."""

from .manager import (
    MCPToolsManager,
    _mcp_manager,
    _get_mcp_tools_sync,
    _close_mcp_sync,
    MCPResourceInfo,
    MCPPromptInfo,
    _get_mcp_resources_info_sync,
    _get_mcp_prompts_info_sync,
)
from .mcp import MCP_SERVERS_CONFIG
from .mcp_resources_prompts import (
    get_mcp_resources_info,
    get_mcp_prompts_info,
    get_mcp_resources_info_for_prompt,
    get_mcp_prompts_info_for_prompt,
    get_mcp_tools_info_for_prompt,
    get_mcp_all_info_for_prompt,
)

__all__ = [
    "MCPToolsManager",
    "MCP_SERVERS_CONFIG",
    "_mcp_manager",
    "_get_mcp_tools_sync",
    "_close_mcp_sync",
    # MCP resources and prompts.
    "MCPResourceInfo",
    "MCPPromptInfo",
    "_get_mcp_resources_info_sync",
    "_get_mcp_prompts_info_sync",
    "get_mcp_resources_info",
    "get_mcp_prompts_info",
    "get_mcp_resources_info_for_prompt",
    "get_mcp_prompts_info_for_prompt",
    "get_mcp_tools_info_for_prompt",
    "get_mcp_all_info_for_prompt",
]
