"""Create and configure the Deep Agent instance."""

import os
import logging

from langchain_openai import ChatOpenAI
from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend, CompositeBackend
from langgraph.store.memory import InMemoryStore
from langgraph.checkpoint.memory import MemorySaver

from Financial_Agent.config import Config
from Financial_Agent.tools import NATIVE_TOOLS, MCP_TOOLS
from Financial_Agent.subagents import get_all_subagents
from dotenv import load_dotenv

# Load environment variables.
load_dotenv()

# Configure logging.
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

# Reduce noisy logs from third-party libraries.
logging.getLogger("httpx").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)
# logging.getLogger("Financial_Agent.mcp.manager").setLevel(logging.CRITICAL)
logging.getLogger("deepagents.middleware.skills").setLevel(logging.CRITICAL)

# LLM configuration (TokenHub or any OpenAI-compatible provider, resolved
# through Config so legacy QWEN_* variables keep working).
QWEN_MODEL = Config.get_llm_model()
QWEN_API = Config.get_llm_api_key()
QWEN_URL = Config.get_llm_url()


def setup_agent(conversation_name: str | None = None) -> object:
    """Setup and return the deep agent.

    Args:
        conversation_name: Optional name used to isolate conversation history.

    Returns:
        A configured Deep Agent instance.
    """
    # Ensure required directories exist.
    Config.ensure_directories()

    store = InMemoryStore()

    # Resolve configured paths.
    memory_dir = Config.get_memory_dir()
    skills_dir = Config.get_skills_dir()
    workspace_dir = Config.get_workspace_dir()

    # Get conversation history and memory files.
    conversation_history_file = Config.get_conversation_history_file(conversation_name)
    memory_files = Config.get_memory_files()

    # Combine the conversation history file with persistent memory files.
    all_memory_files = [conversation_history_file] + memory_files

    # Use logging for diagnostics instead of print statements.
    logger.debug(f"Root directory: {Config.get_root_dir()}")
    logger.debug(f"Skills path: {skills_dir}")
    logger.debug(f"Memory path: {memory_dir}")
    logger.debug(f"Workspace path: {workspace_dir}")
    logger.debug(f"Conversation history file: {conversation_history_file}")
    logger.debug(f"Memory files count: {len(memory_files)}")
    logger.debug("Memory files loaded:")
    for f in memory_files:
        logger.debug(f"  - {f}")

    # Validate model credentials.
    logger.info("=" * 80)
    logger.info("Validating required credentials...")
    logger.info("=" * 80)
    cred_result = Config.validate_credentials()

    if not cred_result["valid"]:
        logger.error("❌ Credential validation failed.")
        logger.error(f"Missing required credentials: {', '.join(cred_result['missing'])}")
        logger.error("Set these credentials in the .env file or environment:")
        for missing in cred_result["missing"]:
            logger.error(f"  - {missing}")
        raise ValueError(
            f"Missing required credentials: {', '.join(cred_result['missing'])}. "
            f"Please set them in environment variables or .env file."
        )

    # Check image-generation configuration (TokenHub Seedream models).
    image_model = Config.get_image_model()
    image_size = os.getenv("IMAGE_SIZE_DEFAULT", "")
    if not image_model:
        logger.warning("⚠️  IMAGE_MODEL is not configured in the .env file.")
        logger.warning("   Image generation may not work.")
    else:
        logger.info(f"✓ IMAGE_MODEL: {image_model}")
    if image_size:
        logger.info(f"✓ IMAGE_SIZE: {image_size}")

    logger.info("=" * 80)

    # Main backend used by file tools such as ls, read_file, and write_file.
    def make_backend(runtime: object) -> CompositeBackend:
        # Get the project root without a trailing slash.
        root_dir = Config.get_root_dir()

        # Resolve the tools and MCP configuration directories.
        tools_dir = os.path.dirname(
            os.path.join(root_dir, "src", "Financial_Agent", "tools", "tools.py")
        )
        mcp_dir = os.path.dirname(
            os.path.join(root_dir, "src", "Financial_Agent", "mcp_servers", "mcp.py")
        )

        # Map virtual paths to local directories.
        routes = {}
        for path, dir_path in [
            ("/skills/", skills_dir),
            ("/memories/", memory_dir),
            ("/workspace/", workspace_dir),
            ("/tools/", tools_dir),
            ("/mcp_servers/", mcp_dir),
        ]:
            routes[path] = FilesystemBackend(root_dir=dir_path, virtual_mode=True)

        return CompositeBackend(
            default=FilesystemBackend(root_dir=root_dir), routes=routes
        )

    # Get all dynamically registered subagents.
    # Subagents are defined with @subagent in subagents/subagents.py.
    subagents_list = get_all_subagents()
    # Ensure the values match the types expected by create_deep_agent.
    subagents = subagents_list if subagents_list else []  # type: ignore

    # Tool review configuration.
    # Read-only tools (searches, lookups, file reads and listing) run WITHOUT
    # review. An approval interrupt holds up every tool call in the same
    # model turn: when a read-only call in a parallel batch requires review,
    # the whole batch pauses for the approval timeout and the paused turn is
    # then replayed. Keeping read-only tools off the review path removes
    # that stall entirely.
    # Only state-changing tools require approval. edit_file review is
    # path-scoped by the stream processor: edits confined to the
    # regenerable /workspace/ route are auto-approved there, while
    # /memories/ and other routes keep human review. Set
    # EDIT_FILE_REVIEW=false in .env to auto-approve ALL file edits for
    # unattended runs (batch execution, scheduled tasks).
    edit_file_review_enabled = os.getenv("EDIT_FILE_REVIEW", "true").strip().lower() not in (
        "false",
        "0",
        "no",
        "off",
    )
    interrupt_on = {
        # Read-only tools run without review.
        "web_search": False,  # Read-only web search.
        "database_search": False,  # Read-only database lookup.
        "get_company_profile": False,  # Read-only company profile lookup.
        # Read-only file-system tools run without review.
        "read_file": False,  # File reads run without review.
        "ls": False,  # Directory listing runs without review.
        "glob": False,  # File search runs without review.
        # Workspace writes run without review (SubAgent write_file calls are
        # auto-approved by the stream processor).
        "write_file": False,
        # State-changing tools require approval.
        "edit_file": (
            {"allowed_decisions": ["approve", "reject"]} if edit_file_review_enabled else False
        ),  # Reviewed unless EDIT_FILE_REVIEW=false; /workspace/** targets are auto-approved by the stream processor.
        "mkdir": {"allowed_decisions": ["approve", "reject"]},  # Directory creation requires approval.
    }
    if not edit_file_review_enabled:
        logger.info(
            "EDIT_FILE_REVIEW=false: edit_file calls run without human approval (unattended mode)."
        )

    # Add settings for dynamically discovered tools.
    from Financial_Agent.tools import get_interrupt_config

    dynamic_config = get_interrupt_config()

    # Merge configurations so dynamically discovered tools receive a default setting.
    interrupt_on.update(dynamic_config)

    # Create the LLM instance.
    qwen_llm = ChatOpenAI(
        model=QWEN_MODEL,
        base_url=QWEN_URL,
        api_key=QWEN_API,
    )

    # Checkpoint saver.
    checkpointer = MemorySaver()

    # Generate the complete system prompt.
    system_prompt = Config.generate_system_prompt()

    # Get all native tools through automatic discovery.
    native_tools = list(NATIVE_TOOLS)
    logger.info("Loading tools...")
    logger.info(f"Loaded {len(native_tools)} native tool(s).")

    # Keep generate_image available only to its dedicated subagent.
    # main_agent_tools = [t for t in native_tools ]
    main_agent_tools = [t for t in native_tools if t.name != "generate_image"]
    logger.info(f"Main agent tools: {len(main_agent_tools)} (generate_image is reserved for a subagent).")

    logger.info(f"Final interrupt_on config: {interrupt_on}")
    # Create the Deep Agent.
    agent = create_deep_agent(
        model=qwen_llm,
        memory=all_memory_files,  # Conversation history and persistent memory files.
        skills=["/skills/"],  # Use the configured Skills directory.  original version is skills=[skills_dir]
        store=store,
        backend=make_backend,
        subagents=subagents,
        tools=[*main_agent_tools, *MCP_TOOLS],  # Main-agent native and MCP tools.
        interrupt_on=interrupt_on,
        checkpointer=checkpointer,
        system_prompt=system_prompt,
    )

    logger.info(f"Loaded {len(all_memory_files)} memory file(s).")
    logger.info("=" * 80)

    return agent


__all__ = ["setup_agent"]
