"""
SubAgent definition and registration system.

This module contains:
1. The `@subagent` decorator factory.
2. A registry for discovering and collecting local SubAgent definitions.
"""

from typing import Any

from langchain_openai import ChatOpenAI


def subagent(
    name: str,
    description: str,
    model_config: dict[str, Any],
    system_prompt: str = "",
    skills: list[str] | None = None,
    tools: list[str] | None = None,
) -> Any:
    """Create a decorator for defining a local SubAgent.

    The decorator marks a function as a SubAgent definition.

    Args:
        name: Unique SubAgent name.
        description: Description of the SubAgent's purpose.
        model_config: Model configuration dictionary. Supported keys include
            `model`, `base_url`, `api_key`, and `temperature`.
        system_prompt: System prompt that defines the SubAgent's behavior.
        skills: Optional list of associated Skill names.
        tools: Optional list of dedicated tool names.

    Usage:
        @subagent(
            name="writer-agent",
            description="Writes articles and analysis",
            model_config={"model": "xxx", "temperature": 0.7},
            system_prompt="You are a writer..."
        )
        def writer_agent():
            pass

    Notes:
        - The decorated function does not need an implementation.
        - The decorator attaches a `_subagent_config` attribute to the function.
        - The registry dynamically creates the local SubAgent configuration.
    """

    def decorator(func: Any) -> Any:
        # Attach the SubAgent configuration to the function.
        func._subagent_config = {
            "name": name,
            "description": description,
            "model_config": model_config,
            "system_prompt": system_prompt,
            "skills": skills or [],
            "tools": tools or [],
        }
        return func

    return decorator


class SubAgentRegistry:
    """Registry for local SubAgent definitions.

    Features:
    - Automatically discover and load SubAgent definitions.
    - Cache results for better performance.
    - Support definition edits and cache refreshes.
    """

    def __init__(self) -> None:
        self._cached_subagents: list[dict[str, Any]] | None = None

    def _collect_all_subagents(self) -> list[dict[str, Any]]:
        """Collect all local SubAgent definitions dynamically.

        Scan the definitions module for functions decorated with `@subagent`
        and convert them into SubAgent configuration dictionaries.

        Returns:
            A list of SubAgent configuration dictionaries.
        """
        if self._cached_subagents is None:
            self._cached_subagents = self._scan_and_convert()
        return self._cached_subagents

    def _scan_and_convert(self) -> list[dict[str, Any]]:
        """Scan for SubAgent definitions and convert them.

        Find functions with a `_subagent_config` attribute in the definitions
        module and convert them into local SubAgent configurations.

        Returns:
            A list of converted SubAgent configurations.
        """
        import sys

        subagents: list[dict[str, Any]] = []

        # Import the definitions module by name to avoid a circular import.
        try:
            subagents_module = sys.modules.get("Financial_Agent.subagents.subagents")
            if subagents_module is None:
                # Import the definitions module on demand.
                import importlib

                subagents_module = importlib.import_module(
                    "Financial_Agent.subagents.subagents"
                )

            # Inspect all objects in the definitions module.
            for name in dir(subagents_module):
                obj = getattr(subagents_module, name)

                # Select callables marked with a `_subagent_config` attribute.
                if callable(obj) and hasattr(obj, "_subagent_config"):
                    config = obj._subagent_config

                    try:
                        # Create a ChatOpenAI model instance.
                        model = ChatOpenAI(**config["model_config"])

                        # Resolve tool-name strings to tool objects.
                        tool_objects = self._resolve_tools(config.get("tools", []))

                        # Build the configuration for a local SubAgent.
                        subagent_config: dict[str, Any] = {
                            "model": model,
                            "name": config["name"],
                            "description": config["description"],
                            "system_prompt": config["system_prompt"],
                            "tools": tool_objects,
                        }

                        subagents.append(subagent_config)

                    except Exception as e:
                        print(
                            f"Warning: Failed to create SubAgent '{config.get('name', name)}': {e}"
                        )

        except Exception as e:
            print(f"Warning: Failed to scan subagents module: {e}")

        return subagents

    def _resolve_tools(self, tool_names: list[str]) -> list[Any]:
        """Resolve tool-name strings to tool objects.

        Custom tools must be defined in `NATIVE_TOOLS`.

        Args:
            tool_names: List of tool names.

        Returns:
            List of resolved tool objects.
        """
        if not tool_names:
            return []

        # Tools provided by the DeepAgents backend need no explicit resolution.
        BACKEND_TOOLS = {
            "read_file", "write_file", "edit_file", "ls", "glob", "grep",
            "mkdir", "search", "arithmetic", "calculator", "python_repl", "bash",
        }

        try:
            from Financial_Agent.tools.registry import NATIVE_TOOLS

            native_tool_names = {t.name for t in NATIVE_TOOLS}
            tools = []
            skipped_tools = []

            for tool_name in tool_names:
                if tool_name in native_tool_names:
                    # Find the matching tool in NATIVE_TOOLS.
                    for t in NATIVE_TOOLS:
                        if t.name == tool_name:
                            tools.append(t)
                            break
                elif tool_name in BACKEND_TOOLS:
                    # Backend tools are handled automatically by DeepAgents.
                    pass
                else:
                    skipped_tools.append(tool_name)

            # Warn only when a requested tool cannot be resolved.
            if skipped_tools:
                print(
                    f"Warning: Tools not found (skipping): {', '.join(skipped_tools)}"
                )

            return tools
        except Exception as e:
            print(f"Warning: Failed to resolve tools: {e}")
            return []

    def get_all(self) -> list[dict[str, Any]]:
        """Return all registered local SubAgents.

        Returns:
            List of SubAgent configuration dictionaries.
        """
        return self._collect_all_subagents()

    def get_by_name(self, name: str) -> dict[str, Any] | None:
        """Return a registered SubAgent by name.

        Args:
            name: SubAgent name.

        Returns:
            Matching SubAgent configuration, or None if no match is found.
        """
        for subagent in self._collect_all_subagents():
            if subagent["name"] == name:
                return subagent
        return None

    def clear_cache(self) -> None:
        """Clear the cache and force a fresh scan.

        Useful in tests or when definitions have changed.
        """
        self._cached_subagents = None

    def __iter__(self) -> Any:
        """Support iteration over registered SubAgents."""
        return iter(self._collect_all_subagents())

    def __len__(self) -> int:
        """Support the `len()` function."""
        return len(self._collect_all_subagents())

    def __getitem__(self, index: int) -> dict[str, Any]:
        """Support indexed access."""
        return self._collect_all_subagents()[index]

    def __repr__(self) -> str:
        """Return a readable representation of the registry."""
        return f"SubAgentRegistry(count={len(self)})"


# Global registry instance.
_registry = SubAgentRegistry()


# Convenience accessors.
def get_all_subagents() -> list[dict[str, Any]]:
    """Return all registered local SubAgents.

    Returns:
        List of SubAgent configuration dictionaries.
    """
    return _registry.get_all()


def get_subagent_by_name(name: str) -> dict[str, Any] | None:
    """Return a registered SubAgent by name.

    Args:
        name: SubAgent name.

    Returns:
        Matching SubAgent configuration, or None if no match is found.
    """
    return _registry.get_by_name(name)


def clear_subagents_cache() -> None:
    """Clear the SubAgent cache.

    Force a fresh scan of all SubAgent definitions.
    """
    _registry.clear_cache()


def get_registry() -> SubAgentRegistry:
    """Return the registry instance.

    Returns:
        The `SubAgentRegistry` instance.
    """
    return _registry
