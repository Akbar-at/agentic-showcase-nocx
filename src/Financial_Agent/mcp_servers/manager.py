"""Manage MCP clients and discover tools, resources, and prompts.

The manager supports stateful sessions, interceptors, progress callbacks,
logging, and time-based caching. Server configuration is passed directly to
the MCP client.
"""

import asyncio
import logging
import sys
import time
from dataclasses import dataclass, field
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langchain_mcp_adapters.callbacks import Callbacks

from Financial_Agent.mcp_servers.interceptors import (
    auth_and_error_interceptor,
    progress_callback,
)
from Financial_Agent.mcp_servers.mcp import MCP_SERVERS_CONFIG

# Import ExceptionGroup support when available.
try:
    from exceptiongroup import BaseExceptionGroup
    HAS_EXCEPTIONGROUP = True
except ImportError:
    HAS_EXCEPTIONGROUP = False
    # Provide a small fallback when ExceptionGroup is unavailable.
    def flatten_exceptions(exc):
        """Return the exception as a single-item list."""
        if isinstance(exc, (Exception, BaseException)):
            return [exc]
        return []

# from Financial_Agent.mcp_servers.mcp_logger import setup_mcp_logger

# Configure logging.
logger = logging.getLogger(__name__)


# # Configure a dedicated MCP log handler.
# setup_mcp_logger()


# =============================================================================
# Data models.
# =============================================================================

@dataclass
class MCPResourceInfo:
    """Metadata for an MCP resource, excluding its contents."""
    uri: str
    name: str
    description: str


@dataclass
class MCPPromptInfo:
    """Metadata and optional content for an MCP prompt."""
    name: str
    description: str
    arguments: list[dict] = field(default_factory=list)
    # Prompt content may be included in the agent's system context.
    content: str = ""


def _contains_cjk_text(value: str) -> bool:
    """Check whether text contains common CJK Unified Ideographs."""
    return any(
        0x3400 <= ord(character) <= 0x4DBF
        or 0x4E00 <= ord(character) <= 0x9FFF
        or 0xF900 <= ord(character) <= 0xFAFF
        for character in value
    )


def _english_prompt_content(value: str) -> str:
    """Keep legacy prompt retrieval compatible without exposing CJK text to the agent."""
    if _contains_cjk_text(value):
        return (
            "The server prompt was retrieved, but its non-English content was withheld "
            "from the English agent context. Use the available English tool and resource "
            "descriptions, and ask for an English prompt if needed."
        )
    return value


def _english_resource_description(value: str, server_name: str) -> str:
    """Replace a legacy non-English resource description with an English fallback."""
    if _contains_cjk_text(value):
        return f"Resource provided by the MCP server '{server_name}'."
    return value


def _extract_prompt_text(result: Any) -> str:
    """Extract prompt text from current and legacy MCP result shapes."""
    messages = getattr(result, "messages", result)
    if not isinstance(messages, (list, tuple)):
        messages = [messages]

    content_parts = []
    for message in messages:
        content = getattr(message, "content", message)
        if isinstance(content, (list, tuple)):
            for part in content:
                text = getattr(part, "text", part)
                content_parts.append(text if isinstance(text, str) else str(text))
        else:
            text = getattr(content, "text", content)
            content_parts.append(text if isinstance(text, str) else str(text))

    return _english_prompt_content("\n".join(content_parts))


class MCPToolsManager:
    """Manage MCP connections and cache discovered server capabilities.

    The manager reuses a client, supports stateful sessions and interceptors,
    and exposes tools without adding a project-specific wrapper.
    """

    def __init__(self, cache_ttl: int = 300) -> None:
        """Initialize the MCP tools manager.

        Args:
            cache_ttl: Cache lifetime in seconds. Defaults to five minutes.
        """
        self._client: Any | None = None
        self._tools_cache: dict[str, Any] = {}
        self._cache_ttl: int = cache_ttl

    async def _get_client(self) -> MultiServerMCPClient:
        """Return the shared MCP client, creating it on first use."""
        if self._client is None:
            # Prefix discovered tool names with their server names.
            self._client = MultiServerMCPClient(
                MCP_SERVERS_CONFIG,
                tool_interceptors=[auth_and_error_interceptor],
                callbacks=Callbacks(on_progress=progress_callback),
                tool_name_prefix=True,  # Tool names use the form "server_toolname".
            )
            logger.info("Initializing MCP client")

        return self._client

    async def get_tools(self, server_name: str | None = None) -> list[Any]:
        """Discover MCP tools from one server or all configured servers.

        Args:
            server_name: Optional server name, such as "fetch".

        Returns:
            A list of MCP tools.
        """
        cache_key = server_name or "all"

        # Reuse a fresh cache entry when available.
        if cache_key in self._tools_cache:
            tools, timestamp = self._tools_cache[cache_key]
            if time.time() - timestamp < self._cache_ttl:
                logger.debug(f"Returning cached tools for {cache_key}")
                return tools

        # Get the MCP client.
        client = await self._get_client()

        if server_name:
            # Use a stateful session for the selected server.
            logger.info(f"Loading tools from MCP server {server_name}")
            async with client.session(server_name) as session:
                tools = await load_mcp_tools(session)
        else:
            # Discover tools from all configured servers.
            logger.info("Loading tools from all configured MCP servers")
            tools = await client.get_tools()

        # Cache the discovered tools.
        self._tools_cache[cache_key] = (tools, time.time())
        logger.info("Discovered %s MCP tools for %s", len(tools), cache_key)

        return tools

    async def get_tools_dict(self) -> dict[str, Any]:
        """Return all discovered tools as a name-to-tool mapping.

        Returns:
            A dictionary mapping tool names to tool objects.
        """
        all_tools = await self.get_tools()
        return {tool.name: tool for tool in all_tools}

    async def get_server_tools(self, server_name: str) -> dict[str, Any]:
        """Return a name-to-tool mapping for one server.

        Args:
            server_name: MCP server name.

        Returns:
            A dictionary mapping tool names to tool objects.
        """
        tools = await self.get_tools(server_name)
        return {tool.name: tool for tool in tools}

    async def close(self) -> None:
        """Reset the client and clear cached capabilities."""
        if self._client:
            # MultiServerMCPClient may not expose close, so reset local state.
            self._client = None
            self._tools_cache.clear()
            # logger.info("MCP client closed")

    async def clear_cache(self) -> None:
        """Clear cached MCP capabilities."""
        self._tools_cache.clear()
        logger.info("MCP tools cache cleared")

    def get_cache_info(self) -> dict[str, Any]:
        """Return cache size, lifetime, and entry freshness.

        Returns:
            A dictionary describing the current cache state.
        """
        info = {
            "cache_size": len(self._tools_cache),
            "cache_ttl": self._cache_ttl,
            "cached_servers": list(self._tools_cache.keys()),
            "cache_entries": {},
        }

        for key, (tools, timestamp) in self._tools_cache.items():
            age = time.time() - timestamp
            info["cache_entries"][key] = {
                "tools_count": len(tools),
                "age_seconds": round(age, 2),
                "fresh": age < self._cache_ttl,
            }

        return info

    # =============================================================================
    # Resource and prompt discovery.
    # =============================================================================

    async def get_resources_info(self, server_name: str | None = None) -> list[MCPResourceInfo]:
        """Get MCP resource metadata without reading resource contents.

        Args:
            server_name: Optional server name to query.

        Returns:
            A list of resource metadata records.
        """
        cache_key = f"resources:{server_name or 'all'}"

        # Reuse a fresh cache entry when available.
        if cache_key in self._tools_cache:
            resources, timestamp = self._tools_cache[cache_key]
            if time.time() - timestamp < self._cache_ttl:
                logger.debug(f"Returning cached resources for {cache_key}")
                return resources

        client = await self._get_client()
        resources: list[MCPResourceInfo] = []

        def log_exception(name: str, exc: BaseException):
            """Log expected server errors separately from unexpected failures."""
            # Expected errors include unsupported methods and connection issues.
            business_errors = [
                "Method not found",
                "URL is required",
                "not implemented",
                "unhandled errors in a TaskGroup",  # MCP server connection issue
                "ExceptionGroup",  # Often wraps an MCP connection issue
            ]
            is_business_error = any(err in str(exc) for err in business_errors)

            if HAS_EXCEPTIONGROUP and isinstance(exc, BaseExceptionGroup):
                for e in exc.exceptions:
                    if is_business_error or any(err in str(e) for err in business_errors):
                        logger.debug(f"[MCP] {name}: {type(e).__name__} - {e}")
                    else:
                        logger.warning(f"[MCP] Failed {name}: {type(e).__name__} - {e}")
            else:
                if is_business_error:
                    logger.debug(f"[MCP] {name}: {type(exc).__name__} - {exc}")
                else:
                    logger.warning(f"[MCP] Failed {name}: {type(exc).__name__} - {exc}")

        if server_name:
            # Get resources from the selected server.
            try:
                resource_blobs = await client.get_resources(server_name)
                for blob in resource_blobs:
                    resources.append(MCPResourceInfo(
                        uri=blob.metadata.get("uri", ""),
                        name=blob.metadata.get("name", ""),
                        description=_english_resource_description(
                            blob.metadata.get("description", ""), server_name
                        ) or f"Resource provided by the MCP server '{server_name}'.",
                    ))
            except BaseException as e:
                log_exception(server_name, e)
        else:
            # Get resources from every configured server.
            server_names = list(MCP_SERVERS_CONFIG.keys())
            for name in server_names:
                try:
                    resource_blobs = await client.get_resources(name)
                    for blob in resource_blobs:
                        resources.append(MCPResourceInfo(
                            uri=blob.metadata.get("uri", ""),
                            name=blob.metadata.get("name", ""),
                            description=_english_resource_description(
                                blob.metadata.get("description", ""), name
                            ) or f"Resource provided by the MCP server '{name}'.",
                        ))
                except BaseException as e:
                    log_exception(name, e)

        # Cache the discovered resources.
        self._tools_cache[cache_key] = (resources, time.time())
        logger.info("Discovered %s MCP resources for %s", len(resources), cache_key)

        return resources

    async def get_prompts_info(self, server_name: str | None = None) -> list[MCPPromptInfo]:
        """Get MCP prompt metadata and content.

        Args:
            server_name: Optional server name to query.

        Returns:
            A list of prompt metadata records.
        """
        cache_key = f"prompts:{server_name or 'all'}"

        # Reuse a fresh cache entry when available.
        if cache_key in self._tools_cache:
            prompts, timestamp = self._tools_cache[cache_key]
            if time.time() - timestamp < self._cache_ttl:
                logger.debug(f"Returning cached prompts for {cache_key}")
                return prompts

        client = await self._get_client()
        prompts: list[MCPPromptInfo] = []

        def log_exception(name: str, exc: BaseException):
            """Log expected server errors separately from unexpected failures."""
            # Expected errors include unsupported methods and connection issues.
            business_errors = [
                "Method not found",
                "URL is required",
                "not implemented",
                "unhandled errors in a TaskGroup",  # MCP server connection issue
                "ExceptionGroup",  # Often wraps an MCP connection issue
            ]
            is_business_error = any(err in str(exc) for err in business_errors)

            if HAS_EXCEPTIONGROUP and isinstance(exc, BaseExceptionGroup):
                for e in exc.exceptions:
                    if is_business_error or any(err in str(e) for err in business_errors):
                        logger.debug(f"[MCP] {name}: {type(e).__name__} - {e}")
                    else:
                        logger.warning(f"[MCP] Failed {name}: {type(e).__name__} - {e}")
            else:
                if is_business_error:
                    logger.debug(f"[MCP] {name}: {type(exc).__name__} - {exc}")
                else:
                    logger.warning(f"[MCP] Failed {name}: {type(exc).__name__} - {exc}")

        if server_name:
            # Get prompts from the selected server.
            try:
                async with client.session(server_name) as session:
                    # Retrieve the prompt content.
                    messages = await session.get_prompt("instruction_manual")
                    content_parts = []
                    for msg in messages:
                        if hasattr(msg, "content") and isinstance(msg.content, str):
                            content_parts.append(msg.content)
                        elif hasattr(msg, "content"):
                            content_parts.append(str(msg.content))
                    content = "\n".join(content_parts)

                    prompts.append(MCPPromptInfo(
                        name="instruction_manual",
                        description="Finance teaching assistant instructions.",
                        arguments=[],
                        content=content,
                    ))
            except BaseException as e:
                log_exception(f"get prompt for {server_name}", e)
        else:
            # Get prompts from every configured server.
            server_names = list(MCP_SERVERS_CONFIG.keys())
            for name in server_names:
                try:
                    async with client.session(name) as session:
                        # Request the known prompt.
                        for prompt_name in ["instruction_manual"]:
                            try:
                                result = await session.get_prompt(prompt_name)
                                # Current GetPromptResult objects expose messages.
                                content_parts = []
                                if hasattr(result, 'messages'):
                                    messages = result.messages
                                else:
                                    messages = [result]  # Support the legacy result shape.
                                for msg in messages:
                                    if hasattr(msg, "content"):
                                        # TextContent exposes its text in the .text attribute.
                                        if hasattr(msg.content, 'text'):
                                            content_parts.append(msg.content.text)
                                        elif isinstance(msg.content, str):
                                            content_parts.append(msg.content)
                                        else:
                                            content_parts.append(str(msg.content))
                                content = "\n".join(content_parts)

                                prompts.append(MCPPromptInfo(
                                    name=f"{name}:{prompt_name}",
                                    description=f"Usage guide provided by the {name} server.",
                                    arguments=[],
                                    content=content,
                                ))
                            except BaseException as e:
                                log_exception(f"get prompt {prompt_name} for {name}", e)
                except BaseException as e:
                    log_exception(f"session for {name}", e)

        # Cache the discovered prompts.
        self._tools_cache[cache_key] = (prompts, time.time())
        logger.info("Discovered %s MCP prompts for %s", len(prompts), cache_key)

        return prompts


# Shared manager instance.
_mcp_manager = MCPToolsManager()


# =============================================================================
# Convenience functions retained for backward compatibility.
# =============================================================================


def _get_mcp_tools_sync() -> list[Any]:
    """Synchronously get all MCP tools for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        # Schedule the coroutine on the running event loop.
        future = asyncio.ensure_future(_mcp_manager.get_tools())
        return loop.run_until_complete(future)
    else:
        return loop.run_until_complete(_mcp_manager.get_tools())


async def _get_mcp_tools_async() -> list[Any]:
    """Asynchronously get all MCP tools."""
    return await _mcp_manager.get_tools()


async def _get_mcp_tools_dict_async() -> dict[str, Any]:
    """Asynchronously get all MCP tools as a name-to-tool mapping."""
    return await _mcp_manager.get_tools_dict()


def _close_mcp_sync() -> None:
    """Synchronously reset MCP state for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            future = asyncio.ensure_future(_mcp_manager.close())
            loop.run_until_complete(future)
        else:
            loop.run_until_complete(_mcp_manager.close())
    except RuntimeError:
        pass


# =============================================================================
# Convenience functions for resources and prompts.
# =============================================================================

def _get_mcp_resources_info_sync() -> list[MCPResourceInfo]:
    """Synchronously get MCP resource metadata for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        future = asyncio.ensure_future(_mcp_manager.get_resources_info())
        return loop.run_until_complete(future)
    else:
        return loop.run_until_complete(_mcp_manager.get_resources_info())


def _get_mcp_prompts_info_sync() -> list[MCPPromptInfo]:
    """Synchronously get MCP prompt metadata for backward compatibility."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    if loop.is_running():
        future = asyncio.ensure_future(_mcp_manager.get_prompts_info())
        return loop.run_until_complete(future)
    else:
        return loop.run_until_complete(_mcp_manager.get_prompts_info())


async def _get_mcp_resources_info_async() -> list[MCPResourceInfo]:
    """Asynchronously get MCP resource metadata."""
    return await _mcp_manager.get_resources_info()


async def _get_mcp_prompts_info_async() -> list[MCPPromptInfo]:
    """Asynchronously get MCP prompt metadata."""
    return await _mcp_manager.get_prompts_info()


# =============================================================================
# Public exports.
# =============================================================================

__all__ = [
    "MCPToolsManager",
    "MCP_SERVERS_CONFIG",
    "_mcp_manager",
    "_get_mcp_tools_sync",
    "_get_mcp_tools_async",
    "_get_mcp_tools_dict_async",
    "_close_mcp_sync",
    # Resources and prompts.
    "MCPResourceInfo",
    "MCPPromptInfo",
    "_get_mcp_resources_info_sync",
    "_get_mcp_prompts_info_sync",
    "_get_mcp_resources_info_async",
    "_get_mcp_prompts_info_async",
]
