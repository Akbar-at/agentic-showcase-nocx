"""
MCP tool interceptors

Provides interceptors for MCP tool calls, including authentication,
error handling, and retries.
"""

import asyncio
import logging
from typing import Any

from langchain_mcp_adapters.interceptors import MCPToolCallRequest

# Configure logging.
logger = logging.getLogger(__name__)


async def auth_and_error_interceptor(request: MCPToolCallRequest, handler: Any) -> str:
    """Handle authentication headers, retries, and MCP tool errors.

    The interceptor can add request headers, retry failed calls with
    exponential backoff, and log errors.

    Args:
        request: MCP tool call request.
        handler: Handler that executes the request.

    Returns:
        Tool result or an error message.
    """
    # Add authentication headers dynamically if required.
    headers = request.headers or {}
    # Runtime access may need to be configured for a specific deployment.
    # Authentication values can be supplied here from configuration or environment variables.

    # Retry with exponential backoff.
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            modified_request = request.override(headers=headers)
            result = await handler(modified_request)
            logger.debug(f"Tool {request.name} executed successfully")
            return result
        except Exception as e:
            last_error = e
            if attempt == 2:
                # The final attempt failed.
                logger.error(f"Tool {request.name} failed after 3 attempts: {e}")
                return f"Error: MCP tool execution failed - {str(e)}"
            # Wait 0.5s, 1s, and 2s between attempts.
            wait_time = 0.5 * (2**attempt)
            logger.warning(
                f"Tool {request.name} failed (attempt {attempt + 1}), retrying in {wait_time}s: {e}"
            )
            await asyncio.sleep(wait_time)

    # All retry attempts have failed.
    return f"Error: Tool execution failed after retries - {str(last_error)}"


async def progress_callback(
    progress: float, total: float | None, message: str | None, context: Any
) -> None:
    """Log progress updates from MCP tool calls.

    Args:
        progress: Current progress value.
        total: Total progress value, if available.
        message: Progress message.
        context: MCP call context.
    """
    # Progress callbacks can be frequent, so log them at DEBUG level.
    if total:
        percent = (progress / total) * 100
        logger.debug(f"[{context.server_name}] Progress: {percent:.1f}% - {message}")
    else:
        logger.debug(f"[{context.server_name}] Progress: {progress:.0f}% - {message}")
