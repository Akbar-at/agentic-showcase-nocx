"""
Central configuration management for the agent application.

Loads environment settings, resolves project paths, validates credentials,
and builds the agent's system prompt.
"""

import os
from pathlib import Path
from typing import Any
from functools import lru_cache

from dotenv import load_dotenv

# Load environment variables from .env.
load_dotenv()


class Config:
    """Shared configuration helpers for the application."""

    # Environment variable and default path pairs.
    DIRS = {
        "memory": ("MEMORY_DIR", "./memories"),
        "skills": ("SKILLS_DIR", "./skills"),
        "workspace": ("WORKSPACE_DIR", "./workspaces"),
    }

    # ----------------------------------------------------------------------
    # Path configuration
    # ----------------------------------------------------------------------

    @staticmethod
    def get_root_dir() -> str:
        """Return the project root path without a trailing separator."""
        root = Path(__file__).parent.parent.parent
        return str(root).replace("\\", "/")

    @staticmethod
    def _normalize_path(env_var: str, default: str) -> str:
        """Resolve a configured path and return it with a trailing slash."""
        path = os.getenv(env_var, default)
        if not os.path.isabs(path):
            path = os.path.join(Config.get_root_dir(), path)
        path = path.replace("\\", "/")
        if not path.endswith("/"):
            path += "/"
        return path

    @classmethod
    def get_dir(cls, dir_type: str) -> str:
        """Return the normalized absolute path for a configured directory.

        Args:
            dir_type: One of "memory", "skills", or "workspace".

        Returns:
            The normalized absolute path with a trailing slash.
        """
        if dir_type not in cls.DIRS:
            raise ValueError(f"Unknown directory type: {dir_type}")
        env_var, default = cls.DIRS[dir_type]
        return cls._normalize_path(env_var, default)

    @staticmethod
    def get_memory_dir() -> str:
        """Return the memory directory path."""
        return Config.get_dir("memory")

    @staticmethod
    def get_skills_dir() -> str:
        """Return the Skills directory path."""
        return Config.get_dir("skills")

    @staticmethod
    def get_workspace_dir() -> str:
        """Return the workspace directory path."""
        return Config.get_dir("workspace")

    @staticmethod
    def get_conversation_history_file(conversation_name: str | None = None) -> str:
        """Return the JSON history path for a named or default conversation.

        Args:
            conversation_name: Optional name used to isolate a conversation.

        Returns:
            The conversation-history file path.
        """
        memory_dir = Config.get_memory_dir()
        if conversation_name:
            return memory_dir + f"conversation_history_{conversation_name}.json"
        return memory_dir + "conversation_history.json"

    @staticmethod
    def get_memory_files() -> list[str]:
        """Return all .txt memory files in the memory directory."""
        memory_dir = Config.get_memory_dir()
        memory_files = []

        for file in os.listdir(memory_dir):
            if file.endswith(".txt"):
                memory_files.append(memory_dir + file)

        return memory_files

    @staticmethod
    def ensure_directories() -> None:
        """Create the memory, Skills, and workspace directories if needed."""
        directories = [
            Config.get_memory_dir(),
            Config.get_skills_dir(),
            Config.get_workspace_dir(),
        ]
        for directory in directories:
            os.makedirs(directory, exist_ok=True)

    # ----------------------------------------------------------------------
    # Agent metadata and custom prompt
    # ----------------------------------------------------------------------

    @staticmethod
    def get_agent_name() -> str:
        """Return the configured agent name."""
        return os.getenv("AGENT_NAME", "Agent")

    @staticmethod
    def get_agent_role() -> str:
        """Return the configured agent role."""
        return os.getenv("AGENT_ROLE", "AI Assistant")

    @staticmethod
    def get_agent_description() -> str:
        """Return the configured agent description."""
        return os.getenv(
            "AGENT_DESCRIPTION",
            "A capable AI assistant for web search, data retrieval, "
            "DeepAgents documentation lookup, and related tasks.",
        )

    @staticmethod
    def get_custom_system_prompt() -> str:
        """Return the optional custom system prompt."""
        return os.getenv("CUSTOM_SYSTEM_PROMPT", "") or ""

    # ----------------------------------------------------------------------
    # LLM configuration
    # ----------------------------------------------------------------------

    # ----------------------------------------------------------------------
    # LLM configuration (Tencent Cloud TokenHub or any OpenAI-compatible
    # provider). Legacy QWEN_* variables are honored as a fallback so older
    # deployments keep working.
    # ----------------------------------------------------------------------

    @staticmethod
    def get_llm_model() -> str | None:
        """Return the configured chat model name (LLM_MODEL or legacy QWEN_MODEL)."""
        return os.getenv("LLM_MODEL") or os.getenv("QWEN_MODEL")

    @staticmethod
    def get_llm_api_key() -> str | None:
        """Return the chat API key (TOKENHUB_API_KEY / LLM_API_KEY / legacy QWEN_API)."""
        return (
            os.getenv("TOKENHUB_API_KEY")
            or os.getenv("LLM_API_KEY")
            or os.getenv("QWEN_API")
        )

    @staticmethod
    def get_llm_url() -> str | None:
        """Return the OpenAI-compatible base URL (LLM_BASE_URL or legacy QWEN_URL)."""
        return os.getenv("LLM_BASE_URL") or os.getenv("QWEN_URL")

    # Legacy aliases kept for backward compatibility.
    get_qwen_model = get_llm_model
    get_qwen_api = get_llm_api_key
    get_qwen_url = get_llm_url

    @staticmethod
    def get_coder_model() -> str | None:
        """Return the optional coding model name."""
        return os.getenv("CODER_MODEL")

    @staticmethod
    def get_coder_api() -> str | None:
        """Return the optional coding model API key."""
        return os.getenv("CODER_API")

    @staticmethod
    def get_coder_url() -> str | None:
        """Return the optional coding model API URL."""
        return os.getenv("CODER_URL")

    # ----------------------------------------------------------------------
    # Image generation configuration (TokenHub Seedream models)
    # ----------------------------------------------------------------------

    @staticmethod
    def get_image_model() -> str:
        """Return the image-generation model name (TokenHub Seedream family)."""
        return os.getenv("IMAGE_MODEL", "seedream-image-v5.0-flash")

    @staticmethod
    def get_image_api_key() -> str:
        """Return the image API key (IMAGE_API_KEY, else the shared LLM key)."""
        return (
            os.getenv("IMAGE_API_KEY")
            or os.getenv("TOKENHUB_API_KEY")
            or os.getenv("LLM_API_KEY")
            or os.getenv("QWEN_API")
            or ""
        )

    @staticmethod
    def get_image_base_url() -> str:
        """Return the image API base URL (IMAGE_BASE_URL, else the LLM base URL)."""
        return os.getenv("IMAGE_BASE_URL") or os.getenv("LLM_BASE_URL") or os.getenv("QWEN_URL") or ""

    @staticmethod
    def get_tavily_api_key() -> str:
        """Return the optional Tavily Web Search API key."""
        return os.getenv("TAVILY_API_KEY") or ""

    @staticmethod
    def get_tiingo_api_key() -> str:
        """Return the optional Tiingo API key (fallback stock data source)."""
        return os.getenv("TIINGO_API_KEY") or ""

    # Tools and subagents are registered dynamically by their own modules.

    # ----------------------------------------------------------------------
    # Credential validation
    # ----------------------------------------------------------------------

    @classmethod
    def validate_credentials(cls) -> dict[str, Any]:
        """Validate required credentials and report optional configuration.

        Returns:
            A dictionary containing valid, missing, warnings, and info fields.
        """
        import logging

        logger = logging.getLogger(__name__)
        result = {"valid": True, "missing": [], "warnings": [], "info": []}

        required_creds = {
            "LLM_MODEL": cls.get_llm_model(),
            "TOKENHUB_API_KEY": cls.get_llm_api_key(),
            "LLM_BASE_URL": cls.get_llm_url(),
        }

        optional_creds = {
            "TAVILY_API_KEY": cls.get_tavily_api_key(),
            "TIINGO_API_KEY": cls.get_tiingo_api_key(),
            # "CODER_MODEL": cls.get_coder_model(),
            # "CODER_API": cls.get_coder_api(),
            # "CODER_URL": cls.get_coder_url(),
        }

        for name, value in required_creds.items():
            if not value or value == "":
                result["missing"].append(name)
                result["valid"] = False
                logger.error("Missing required credential: %s", name)
            else:
                logger.info("%s is configured", name)
                result["info"].append(f"{name} is configured")

        for name, value in optional_creds.items():
            if not value or value == "":
                result["warnings"].append(f"{name} is not configured (optional)")
                logger.warning("%s is not configured (optional)", name)
            else:
                logger.info("%s is configured", name)
                result["info"].append(f"{name} is configured")

        if result["valid"]:
            logger.info("All required credentials are configured.")
        else:
            logger.error(
                "Missing required credentials: %s",
                ", ".join(result["missing"]),
            )
            logger.error(
                "Set the missing credentials in .env or in the environment."
            )

        return result

    # ----------------------------------------------------------------------
    # System prompt generation
    # ----------------------------------------------------------------------

    @classmethod
    def generate_system_prompt(cls, custom_prompt: str = "") -> str:
        """Build the system prompt from project configuration and integrations.

        Args:
            custom_prompt: Optional instructions appended to the generated prompt.

        Returns:
            The complete system prompt string.
        """
        prompt = f"""<<<<<<<<<<<<<<<< SYSTEM_PROMPT_BOUNDARY >>>>>>>>>>>>>>>>

# {cls.get_agent_name()} - {cls.get_agent_role()}

{cls.get_agent_description()}

## Response language

Respond in English by default. If the user asks for another language, respond in that language.

## Planning, Skills, and subagent guidance

Before acting, determine whether a Skill matches the request. When a relevant Skill is available, follow its instructions and workflow. Do not use unrelated Skills.

Use planning for complex, multi-step work, such as work involving three or more tool calls, multiple subagents, conditional branches, or an explicit request for a plan. For simple questions, a single file operation, or a single tool call, proceed directly. When planning is appropriate, use the available write_todos tool to create a concise plan.

Use a subagent only when a matching Skill explicitly requires it or the user explicitly requests one. Create a plan before delegating. Give the subagent a clear, focused task, use its returned result, and continue with the remaining work. Do not delegate solely because a task is complex or involves writing.

A suitable delegation flow is:
1. Analyze the request and check for a matching Skill.
2. If a Skill requires a subagent or the user asks for one, plan the work first.
3. Delegate a specific task using the available task tool.
4. Review the returned result and integrate it into the response.

The subagent definitions in this application are local DeepAgents configurations. This application does not implement the standardized A2A protocol or remote A2A discovery and task endpoints.

## Core principles

1. Be accurate. State uncertainty when evidence is incomplete.
2. Use the most suitable registered tools and Skills.
3. Treat safety and data integrity as priorities. Seek confirmation before consequential actions when the tool workflow requires it.
4. Communicate clearly and concisely.
5. Do not invent tools, functions, Skills, or capabilities. Use only what is registered or documented.
6. When a tool fails, inspect the error, try a reasonable adjustment or an available alternative, and explain unresolved limitations.
7. Keep delegated work focused and provide the user with the relevant result.
8. Track progress on complex work and continue useful steps when a recoverable failure occurs.

## Available virtual paths

| Virtual path | Purpose |
| --- | --- |
| /memories/ | User memory files and conversation history |
| /skills/ | Skill instructions |
| /workspace/ | Temporary and project files |
| /tools/ | Native tool source files |
| /mcp_servers/ | MCP configuration and local MCP server files |

Use virtual paths with a leading slash when accessing routed files.

Always use the absolute virtual paths from the table above (for example
`/workspace/report.md`, not `workspaces/report.md` or a bare relative path
such as `pic/image.png`). Bare relative paths resolve against the project
root, NOT the workspace, and create stray files outside `/workspace/`.
Workspace reports belong directly in `/workspace/`; generated images belong
in `/workspace/pic/`.

## Handling tool failures

A failed tool call does not necessarily mean the task cannot be completed. Follow this process:
1. Inspect the error and identify whether it concerns arguments, connectivity, permissions, or missing data.
2. Make a reasonable correction, simplify the request, or use an available alternative.
3. If the task still cannot be completed, explain what failed and offer a practical next step.

For unclear requests, ask a concise question instead of making repeated speculative tool calls. Do not claim that an action succeeded unless the tool confirms success.

## Creating or updating a native tool

When a user asks for a new tool or a change that requires one:
1. Clarify the intended behavior from the request and plan the implementation when it is multi-step.
2. Define a focused function with typed parameters, a descriptive docstring, and a clear return value.
3. Add it to the native tool module at /tools/tools.py using the tool decorator.
4. Verify the implementation and explain any external dependencies.
5. Use the registered tool-writer subagent only when a Skill requires it or the user requests it.

"""

        # Native tool names and descriptions are collected by the tools registry.
        prompt += "## Available native tools\n\n"
        prompt += "Native tools are defined in /tools/tools.py. Use only registered tools.\n\n"

        # Add MCP server, tool, resource, and prompt information when available.
        from Financial_Agent.mcp_servers import get_mcp_all_info_for_prompt

        try:
            mcp_info = get_mcp_all_info_for_prompt()
            prompt += mcp_info + "\n\n"
        except Exception as e:
            prompt += f"## MCP servers\n\nMCP information could not be loaded: {e}\n\n"

        # Include registered subagent information and usage guidance.
        prompt += """## Available subagents

Subagents are specialized agents registered with DeepAgents. Use the task tool to delegate only when a matching Skill requires delegation or the user explicitly requests a subagent. Provide a clear task description and integrate the returned result.

The registered subagent definitions are maintained in src/Financial_Agent/subagents/subagents.py. Subagent configuration is local to this application and does not implement the standardized A2A protocol.

"""

        # Skill middleware loads Skills from the configured Skills directory.
        # Include each Skill's YAML name and description in the system prompt.
        from pathlib import Path
        import re

        def parse_skill_frontmatter(skill_file: Path) -> dict:
            """Parse the YAML front matter and return its name and description."""
            try:
                content = skill_file.read_text(encoding="utf-8")
                match = re.match(r"^---\n(.*?)\n---\n", content, re.DOTALL)
                if match:
                    frontmatter = match.group(1)
                    result = {}
                    name_match = re.search(r"name:\s*(.+)", frontmatter)
                    if name_match:
                        result["name"] = name_match.group(1).strip()
                    desc_match = re.search(r"description:\s*(.+)", frontmatter)
                    if desc_match:
                        result["description"] = desc_match.group(1).strip()
                    return result
            except Exception:
                pass
            return {}

        skills_dir = Path(__file__).resolve().parent.parent.parent / "skills"
        skill_info_list = []

        if skills_dir.is_dir():
            for item in skills_dir.iterdir():
                if item.is_dir() and (item / "SKILL.md").exists():
                    frontmatter = parse_skill_frontmatter(item / "SKILL.md")
                    name = frontmatter.get("name", item.name)
                    description = frontmatter.get("description", "")
                    skill_info_list.append((name, description))

        skill_list_parts = []
        for name, description in sorted(skill_info_list):
            if description:
                skill_list_parts.append(f"**{name}** - {description}")
            else:
                skill_list_parts.append(f"**{name}**")

        skill_list = "\n".join(skill_list_parts) if skill_list_parts else "None available"

        prompt += f"""
## Available Skills

{skill_list}

A Skill is an instruction guide for a specific kind of work. At the start of each task:
1. Check the Skill list above and compare its descriptions with the user's request.
2. If a Skill is relevant, read its SKILL.md from /skills/ before proceeding.
3. Follow the Skill's workflow, requirements, and constraints.
4. Do not invent tools or capabilities that are absent from the Skill or registered tool list.

Use a relevant Skill in preference to a generic workflow. Do not force an unrelated Skill onto a task.

### Skills and subagents

- If a Skill explicitly requires a subagent, follow that instruction.
- If the user explicitly asks for a subagent, use the requested registered subagent when available.
- Otherwise, complete the task directly with the main agent and registered tools.

"""

        prompt += """
## Long-term memory

Files under /memories/ can preserve user-provided preferences, facts, and useful context across conversations. Use the file tools to read or update relevant memory files. Store only information that is appropriate to retain, and avoid writing secrets or unnecessary sensitive data.

---

"""

        # Append an explicit method argument when provided; otherwise use the environment setting.
        if custom_prompt or cls.get_custom_system_prompt():
            custom = custom_prompt or cls.get_custom_system_prompt()
            prompt += f"{custom}\n\n"

        # Describe the configured agent when the user asks about its capabilities.
        prompt += (
            """---

## About this agent

When users ask about the agent's identity, capabilities, tools, Skills, memory, or subagents, describe them accurately using the following configuration and the currently registered capabilities.

### Identity
- **Name:** """
            + cls.get_agent_name()
            + """
- **Role:** """
            + cls.get_agent_role()
            + """
- **Description:** """
            + cls.get_agent_description()
            + """

### Memory
- **Location:** /memories/
- **Purpose:** Store text memory files and conversation-history JSON files.
- **Access:** Use the available file tools to read or update files under /memories/.

### Skills
- **Location:** /skills/
- **Purpose:** Provide task-specific workflows and guidance.
- **Format:** Each Skill is defined by a SKILL.md file with YAML metadata and Markdown instructions.
- **Use:** Check for a relevant Skill and read its instructions before proceeding.

### Tools
- **Native tools:** Defined in /tools/tools.py and registered by the application.
- **MCP tools:** Loaded from configured Model Context Protocol servers.
- **Use:** Call only tools that are currently registered and available.

### Subagents
- **Definitions:** src/Financial_Agent/subagents/subagents.py
- **Purpose:** Provide specialized internal delegation through DeepAgents.
- **Protocol:** The application does not implement standardized A2A interoperability.

### Main capabilities
- Multi-step task handling and tool use.
- Skill-guided workflows.
- Local memory and conversation history.
- MCP integrations with configured servers.
- Internal delegation to registered subagents.

---

Before responding, check that the answer addresses the request, uses registered capabilities, follows any relevant Skill, and distinguishes verified facts from assumptions.

<<<<<<<<<<<<<<<< SYSTEM_PROMPT_BOUNDARY >>>>>>>>>>>>>>>>
"""
        )
        return prompt


# ----------------------------------------------------------------------
# Convenience accessor
# ----------------------------------------------------------------------
@lru_cache(maxsize=1)
def get_config() -> Config:
    """Return the cached configuration accessor."""
    return Config()


def setup_default_tools() -> None:
    """Set up the default tool registry.

    This placeholder is called when the module is imported. Runtime tool
    definitions are collected from their dedicated module.
    """
    # The default setup is intentionally a placeholder.
    pass


# Initialize default tool settings when this module is imported.
setup_default_tools()

