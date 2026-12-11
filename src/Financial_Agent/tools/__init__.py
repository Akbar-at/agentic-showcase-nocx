"""
Tools package

Provides access to native tools and MCP tools.

Modules:
- registry: Tool registration and discovery.
- mcp_tools: MCP tool management.
- tools: Native tool definitions.
"""

# Import the registries and tool accessors.
from .registry import (
    NATIVE_TOOLS,
    get_interrupt_config,
    get_all_native_tools,
    clear_native_tools_cache,
)
from .mcp_tools import (
    MCP_TOOLS,
    get_mcp_tools,
    clear_mcp_tools_cache,
)

# Import the tools module dynamically so new tools do not require changes here.
from Financial_Agent.tools import tools as _tools_module

# Collect public names from tools.py, excluding names that start with an underscore.
__all__ = [
    name for name in dir(_tools_module)
    if not name.startswith("_") and name != "tool"
]

# Re-export the public tools and functions from tools.py.
for name in __all__:
    obj = getattr(_tools_module, name)
    # Avoid re-exporting tool-list objects that are defined by the registries.
    if name not in ("NATIVE_TOOLS", "MCP_TOOLS"):
        globals()[name] = obj
