from typing import TYPE_CHECKING

__version__ = "0.1.0"

# Harden subprocess text decoding and child-process stdio to UTF-8 before
# anything else runs. This prevents the Windows GBK/CP936 UnicodeDecodeError
# in the file-search middleware (ripgrep subprocess output) and replaces the
# site-packages patch that is lost whenever the venv is rebuilt.
from Financial_Agent.utils.encoding import apply_all as _apply_encoding_hardening

_apply_encoding_hardening()

# Public API used by application clients.
from Financial_Agent.repl.interactive import run_interactive_mode, run_single_chat
from Financial_Agent.core.agent import setup_agent
from Financial_Agent.config import Config

# Import these names only for type checking to avoid runtime import cycles.
if TYPE_CHECKING:
    from Financial_Agent.repl.display import AgentDisplay, StepLogger
    from Financial_Agent.mcp_servers import MCPToolsManager
    from Financial_Agent.tools import NATIVE_TOOLS, MCP_TOOLS


__all__ = [
    # Public API.
    "run_interactive_mode",
    "run_single_chat",
    "setup_agent",
    "Config",
    # Type-checking imports.
    "AgentDisplay",
    "StepLogger",
    "MCPToolsManager",
    "NATIVE_TOOLS",
    "MCP_TOOLS",
]
