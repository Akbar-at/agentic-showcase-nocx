"""
MCP tool adapter

Adapts asynchronous MCP tools to synchronous tools for compatibility with
the existing tool-calling system.
"""

import asyncio
from typing import Any
from langchain_core.tools import StructuredTool


class MCPToolsAdapter:
    """Adapt asynchronous MCP tools to synchronous LangChain tools.

    Wraps asynchronous MCP tools so they can be used by the existing
    synchronous agent workflow.
    """

    def __init__(self, mcp_tools: list[Any]) -> None:
        """Initialize the adapter.

        Args:
            mcp_tools: List of asynchronous MCP tools.
        """
        self.mcp_tools: list[Any] = mcp_tools
        self.sync_tools_cache: list[StructuredTool] | None = None

    def get_sync_tools(self) -> list[StructuredTool]:
        """Return the cached list of synchronous MCP tools."""
        if self.sync_tools_cache is None:
            self.sync_tools_cache = []
            for async_tool in self.mcp_tools:
                sync_tool = self._convert_to_sync_tool(async_tool)
                if sync_tool:
                    self.sync_tools_cache.append(sync_tool)
        return self.sync_tools_cache

    def _convert_to_sync_tool(self, async_tool: Any) -> StructuredTool | None:
        """Convert an asynchronous MCP tool to a synchronous tool.

        Args:
            async_tool: The asynchronous MCP tool to convert.

        Returns:
            The synchronous tool, or None if conversion is not possible.
        """
        if not hasattr(async_tool, "ainvoke"):
            # Return tools without asynchronous invocation support unchanged.
            return async_tool

        # Create a synchronous wrapper.
        def sync_wrapper(**kwargs: Any) -> Any:
            """Invoke the asynchronous MCP tool from synchronous code."""
            try:
                # Get or create an event loop.
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)

                return loop.run_until_complete(async_tool.ainvoke(kwargs))
            except Exception as e:
                # Capture exception details for the fallback path.
                import traceback
                tb_str = traceback.format_exc()
                error_msg = str(e) or f"Exception type: {type(e).__name__}"
                error_detail = f"{error_msg}\n{tb_str}" if tb_str.strip() != "NoneType: None\n" else error_msg

                # If the current loop cannot run the tool, try a new loop.
                try:
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    result = new_loop.run_until_complete(async_tool.ainvoke(kwargs))
                    new_loop.close()
                    return result
                except Exception as inner_e:
                    import traceback as tb
                    inner_tb = tb.format_exc()
                    inner_msg = str(inner_e) or f"Exception type: {type(inner_e).__name__}"
                    inner_detail = f"{inner_msg}\n{inner_tb}" if inner_tb.strip() != "NoneType: None\n" else inner_msg
                    return f"Error: Failed to execute MCP tool {async_tool.name}: {inner_detail}"

        # Return the wrapped tool.
        sync_tool = StructuredTool(
            args_schema=async_tool.args_schema,
            description=async_tool.description,
            name=async_tool.name,
            func=sync_wrapper,
        )

        return sync_tool

    def clear_cache(self) -> None:
        """Clear the cached synchronous tools."""
        self.sync_tools_cache = None


# Shared adapter instance.
_mcp_adapter: MCPToolsAdapter | None = None


def get_sync_mcp_tools(mcp_tools: list[Any]) -> list[StructuredTool]:
    """Return the synchronous wrappers for the supplied MCP tools.

    Args:
        mcp_tools: List of asynchronous MCP tools.

    Returns:
        List of synchronous MCP tools.
    """
    global _mcp_adapter
    if _mcp_adapter is None or _mcp_adapter.mcp_tools != mcp_tools:
        _mcp_adapter = MCPToolsAdapter(mcp_tools)
    return _mcp_adapter.get_sync_tools()


def clear_mcp_adapter_cache() -> None:
    """Clear the shared MCP adapter cache."""
    global _mcp_adapter
    if _mcp_adapter:
        _mcp_adapter.clear_cache()
