"""
SubAgent package.

Provide SubAgent decorators, registration, and management utilities.

Main components:
- registry: The `@subagent` decorator, registry, and dynamic discovery.
- subagents: Local SubAgent definitions.

Example:
    from Financial_Agent.subagents import get_all_subagents, subagent

    # Get all registered SubAgents.
    subagents = get_all_subagents()

    # Define a new local SubAgent.
    @subagent(
        name="my-agent",
        description="My custom agent",
        model_config={...},
        system_prompt="..."
    )
    def my_agent():
        pass
"""

from .registry import subagent


# Load registry helpers on first access.
def __getattr__(name):
    """Resolve registry exports lazily."""
    if name == "get_all_subagents":
        from .registry import get_all_subagents

        return get_all_subagents
    elif name == "get_subagent_by_name":
        from .registry import get_subagent_by_name

        return get_subagent_by_name
    elif name == "clear_subagents_cache":
        from .registry import clear_subagents_cache

        return clear_subagents_cache
    elif name == "get_registry":
        from .registry import get_registry

        return get_registry
    elif name == "subagents":
        # Avoid conflicting with the submodule name.
        from . import subagents as _subagents_module

        return _subagents_module
    else:
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


# Public registry interface.
__all__ = [
    "subagent",
    "get_all_subagents",
    "get_subagent_by_name",
    "clear_subagents_cache",
    "get_registry",
]
