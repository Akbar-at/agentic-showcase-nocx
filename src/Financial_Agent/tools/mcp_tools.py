"""Discover, adapt, and cache MCP tools from the MCP manager."""

from typing import Any

# Load environment configuration.
from dotenv import load_dotenv

load_dotenv()


class _MCPToolsDynamicList:
    """Dynamic MCP tool list backed directly by the MCP manager.

    Tools are discovered automatically and cached. Stateful sessions are
    supported, and asynchronous MCP tools are adapted for synchronous callers.
    """

    def __init__(self) -> None:
        self._cached_async_tools: Any = None
        self._cached_sync_tools: Any = None

    async def _collect_async(self) -> list[Any]:
        """Collect the raw asynchronous MCP tools."""
        if self._cached_async_tools is None:
            try:
                # Import lazily to avoid a circular dependency.
                from Financial_Agent.mcp_servers.manager import _mcp_manager

                # The manager returns tools with server-name prefixes.
                self._cached_async_tools = await _mcp_manager.get_tools()
            except Exception as e:
                print(f"Warning: Failed to load MCP tools: {e}")
                self._cached_async_tools = []
        return self._cached_async_tools

    def _collect_sync(self) -> list[Any]:
        """Collect and adapt MCP tools for synchronous callers."""
        if self._cached_sync_tools is None:
            try:
                # Reuse asynchronous discovery for a single collection path.
                import asyncio
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)

                # Get the server-prefixed asynchronous tools.
                async_tools = loop.run_until_complete(self._collect_async())

                # Convert the asynchronous tools with the adapter.
                from Financial_Agent.mcp_servers.adapter import get_sync_mcp_tools
                self._cached_sync_tools = get_sync_mcp_tools(async_tools)
            except Exception as e:
                print(f"Warning: Failed to load MCP tools: {e}")
                self._cached_sync_tools = []

        return self._cached_sync_tools

    def __iter__(self) -> object:
        """Iterate over the discovered tools."""
        return iter(self._collect_sync())

    def __len__(self) -> int:
        """Return the number of discovered tools."""
        return len(self._collect_sync())

    def __getitem__(self, index: int) -> Any:
        """Return a tool by index."""
        return self._collect_sync()[index]

    def __repr__(self) -> str:
        """Return a representation of the discovered tools."""
        return repr(self._collect_sync())

    def clear_cache(self) -> None:
        """Clear the cached asynchronous and synchronous tools."""
        self._cached_async_tools = None
        self._cached_sync_tools = None


# Create the dynamic MCP tool list.
MCP_TOOLS = _MCPToolsDynamicList()


def get_mcp_tools() -> list[Any]:
    """Return the available MCP tools."""
    return list(MCP_TOOLS)


def clear_mcp_tools_cache() -> None:
    """Clear the cached MCP tools."""
    MCP_TOOLS.clear_cache()
