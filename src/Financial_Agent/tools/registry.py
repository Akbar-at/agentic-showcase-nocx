"""Tool registry and dynamic collection helpers."""

from typing import Any
from functools import lru_cache


def _is_tool(obj: Any) -> bool:
    """Return whether an object has the expected tool interface."""
    return (
        hasattr(obj, "name")
        and hasattr(obj, "description")
        and type(obj).__name__ == "StructuredTool"
    )


@lru_cache(maxsize=1)
def _get_cached_native_tools() -> tuple[Any, ...]:
    """Get all native tools, caching the result.

    Scan the tools module for functions decorated with ``@tool``.
    A tuple is returned so the result can be cached by ``lru_cache``.
    """
    import sys

    module = sys.modules.get("Financial_Agent.tools.tools")
    if module is None:
        return ()

    tools = []
    for name in dir(module):
        if name.startswith("_") or name in ["tool", "tool_registry"]:
            continue
        obj = getattr(module, name)
        if _is_tool(obj):
            tools.append(obj)

    return tuple(tools)


class _NativeToolsList:
    """Dynamic tool list that implements the sequence protocol."""

    def __iter__(self) -> object:
        """Support iteration."""
        return iter(_get_cached_native_tools())

    def __len__(self) -> int:
        """Support ``len()``."""
        return len(_get_cached_native_tools())

    def __getitem__(self, index: int) -> Any:
        """Support indexed access."""
        return _get_cached_native_tools()[index]

    def __repr__(self) -> str:
        """Support ``repr()``."""
        return repr(_get_cached_native_tools())

    def clear_cache(self) -> None:
        """Clear the cached tool list."""
        _get_cached_native_tools.cache_clear()


# Create the dynamic native-tool list.
NATIVE_TOOLS = _NativeToolsList()


# Tool review configuration used by ``interrupt_on`` in ``agent.py``.
# Read-only tools (web search, database lookup) run WITHOUT review: an
# approval interrupt holds up every tool call in the same model turn, so a
# reviewed read-only call in a parallel batch stalls the whole batch for
# the approval timeout before the turn is replayed. Only state-changing
# tools belong in review; see agent.py for those settings.
TOOL_INTERRUPT_CONFIG = {
    "web_search": False,  # Read-only web search.
    "database_search": False,  # Read-only database lookup.
    "get_company_profile": False,
    # STEVIA telecom extension: read-only tools run freely ...
    "prioritize_incident_sites": False,
    "compare_dispatch_strategies": False,
    "search_noc_knowledge": False,
    "get_incident_status": False,
    "get_restoration_scorecard": False,
    # ... while actions on the live network / field teams need human approval.
    "remote_reset_site": {"allowed_decisions": ["approve", "reject"]},
    "dispatch_field_teams": {"allowed_decisions": ["approve", "reject"]},
    "mark_site_restored": {"allowed_decisions": ["approve", "reject"]},
    # MCP tools run without review by default. Update this map to change that behavior.
}


def get_interrupt_config() -> dict[str, Any]:
    """Build the review configuration for native tools.

    This is used by ``agent.py`` to build its ``interrupt_on`` configuration.
    """
    config = {}

    # Add explicit settings for built-in tools.
    for tool_name, interrupt_setting in TOOL_INTERRUPT_CONFIG.items():
        config[tool_name] = interrupt_setting

    # Newly discovered tools default to no review.
    all_tools = list(NATIVE_TOOLS)
    for tool_obj in all_tools:
        tool_name = tool_obj.name
        if tool_name not in config:
            # False means the tool can run without a review prompt.
            config[tool_name] = False

    return config


def get_all_native_tools() -> list[Any]:
    """Return all native tools as a list."""
    return list(NATIVE_TOOLS)


def clear_native_tools_cache() -> None:
    """Clear the cached native-tool list."""
    NATIVE_TOOLS.clear_cache()
