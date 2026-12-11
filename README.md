
<div align="center">

# Agent application

**A finance-oriented AI agent application built with LangChain DeepAgents***A modular reference application for teaching agent workflows, local Skills, MCP integrations, and specialized subagent delegation.*

</div>

---

> This repository demonstrates a command-line agent built on LangChain DeepAgents. It includes multi-step task handling, a virtual file-system backend, local memory files, conversation history, MCP integrations, and Skills.
>

- [1. Overview](#1-overview)
  - [1.1 Project scope](#11-project-scope)
  - [1.2 Key capabilities](#12-key-capabilities)
  - [1.3 Example workflows](#13-example-workflows)
  - [1.4 Project structure](#14-project-structure)
- [2. Quickstart](#2-quickstart)
  - [2.1 Prerequisites and configuration](#21-prerequisites-and-configuration)
  - [2.2 Run the application](#22-run-the-application)
  - [2.3 Isolated conversations](#23-isolated-conversations)
  - [2.4 Debug mode](#24-debug-mode)
  - [2.5 Call the Python API](#25-call-the-python-api)
- [3. Extending the application](#3-extending-the-application)
  - [3.1 Memory and conversation history](#31-memory-and-conversation-history)
  - [3.2 Tools](#32-tools)
  - [3.3 Skills](#33-skills)
  - [3.4 Model Context Protocol (MCP)](#34-model-context-protocol-mcp)
  - [3.5 Specialized subagents and A2A scope](#35-specialized-subagents-and-a2a-scope)
- [4. Architecture](#4-architecture)
  - [4.1 Main components](#41-main-components)
  - [4.2 Request flow](#42-request-flow)
  - [4.3 Virtual file-system routes](#43-virtual-file-system-routes)
  - [4.4 Credentials and tool approvals](#44-credentials-and-tool-approvals)
- [5. Advanced usage](#5-advanced-usage)
- [6. FAQ](#6-faq)
- [Validation](#validation)
- [Contributing](#contributing)
- [Credits](#credits)

---

## 1. Overview

### 1.1 Project scope

This repository is a finance-oriented reference application built on LangChain DeepAgents. It provides an executable starting point for developers and instructors who want to explore agent configuration, tools, Skills, MCP servers, file-system access, and delegated work.

The project is a command-line application. It does not include a web UI or a standard A2A service.

### 1.2 Key capabilities

#### Modular components

- **Local tools** are discovered from the tools module and supplied to the main agent.
- **Skills** are Markdown instructions stored under the repository's skills directory.
- **MCP servers** provide tools, resources, and prompts through the Model Context Protocol.
- **Subagents** are configured as specialized agents and registered for delegation by DeepAgents.
- **Memory files and conversation history** are stored under the memories directory.

#### Agent workflow support

- Handles requests that may involve several reasoning and tool-use steps.
- Uses a virtual file-system backend with routes for skills, memories, workspaces, tools, and MCP configuration.
- Supports separate named conversation histories.
- Streams agent activity and can display execution details in debug mode.
- Provides configurable approval checkpoints for selected tools.

#### Finance-oriented examples

The included examples cover company information, macroeconomic research, and real overseas stock-market data retrieval. The Yahoo Finance server uses the yfinance library to fetch live market data, with an automatic Tiingo fallback when Yahoo rate-limits (requires `TIINGO_API_KEY` in `.env`). Data may be delayed depending on the data source.

### 1.3 Example workflows

The workflows below illustrate how the repository combines its components. External data services and credentials may be required for MCP servers that depend on third-party packages or APIs.

#### 1.3.1 Create an illustrated industry overview

**Scenario:** Research an industry, write a structured overview, and generate images for the report.

| Component | Example | Role |
| --- | --- | --- |
| Native tool | web_search | Retrieves source material when configured |
| Skill | industry-research-with-image | Provides the report workflow |
| Subagent | writer-agent | Drafts text from supplied research |
| Subagent | image-generator-agent | Generates images from text prompts |

**Workflow:**

1. The main agent follows the Skill's research and planning steps.
2. The main agent gathers source material using available tools.
3. The writer subagent drafts the report.
4. The image-generation subagent creates the requested illustrations.
5. The main agent assembles the final report and image references.

**Run an example request:**

```bash
uv run main.py --run "Write an illustrated overview of the renewable energy industry."
```

**Relevant files:**

- Skill instructions: [skills/industry-research-with-image/SKILL.md](skills/industry-research-with-image/SKILL.md)
- Subagent definitions: [src/Financial_Agent/subagents/subagents.py](src/Financial_Agent/subagents/subagents.py)

#### 1.3.2 Analyze market data and review a stock quote

**Scenario:** Retrieve major market index levels, look up a company, and use the Yahoo Finance MCP server for real overseas stock data.

| Component | Example | Role |
| --- | --- | --- |
| MCP server | yahoo_finance | Provides real overseas stock quotes, history, and company info |
| Tool | web_search | Searches the web for market news and context via Tavily |
| Skill | macro-economic-analysis | Guides the analysis workflow |

The active MCP configuration is in [src/Financial_Agent/mcp_servers/mcp.py](src/Financial_Agent/mcp_servers/mcp.py). The Yahoo Finance server is local and uses the yfinance library (no API key required), with an optional Tiingo fallback for rate-limit resilience (`TIINGO_API_KEY` in `.env`).

**Run an example request:**

```bash
uv run main.py --run "Get the latest quote for AAPL and summarize the company profile."
```

**Relevant files:**

- Skill instructions: [skills/macro-economic-analysis/SKILL.md](skills/macro-economic-analysis/SKILL.md)
- Yahoo Finance MCP server: [src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py](src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py)

#### 1.3.3 Review financial statements

**Scenario:** Retrieve income, balance-sheet, or cash-flow data for a given ticker and explain the key figures.

| Component | Example | Role |
| --- | --- | --- |
| MCP server | yahoo_finance | Provides financial statements from Yahoo Finance |
| Resource | market://indices | Exposes major US market index levels |
| Tools | get_financial_statements, get_stock_history | Supports financial analysis |
| Prompt | instruction_manual | Provides the server's operating guidance |

**Run an example request:**

```bash
uv run main.py --run "Retrieve the income statement for Microsoft (MSFT) and highlight the key figures."
```

**Relevant files:**

- Yahoo Finance MCP server: [src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py](src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py)

### 1.4 Project structure

<details>
<summary>Expand the project tree</summary>

```text
agent-application/
├── main.py
├── pyproject.toml
├── README.md
├── memories/
│   ├── conversation_history.json
│   └── conversation_history_example.json
├── skills/
│   ├── analyze-company/
│   ├── gold-trading/
│   ├── get-gold-price/
│   ├── industry-research-with-image/
│   ├── macro-economic-analysis/
│   ├── write-memory/
│   ├── write-skill/
│   └── write-tool/
├── src/
│   └── Financial_Agent/
│       ├── config.py
│       ├── core/
│       │   └── agent.py
│       ├── mcp_servers/
│       │   ├── mcp.py
│       │   ├── manager.py
│       │   ├── adapter.py
│       │   ├── interceptors.py
│       │   ├── mcp_resources_prompts.py
│       │   └── servers/
│       ├── repl/
│       ├── subagents/
│       ├── tools/
│       └── utils/
└── workspaces/
```

</details>

The main extension points are:

- [src/Financial_Agent/tools/tools.py](src/Financial_Agent/tools/tools.py) for native tools.
- [src/Financial_Agent/mcp_servers/mcp.py](src/Financial_Agent/mcp_servers/mcp.py) for MCP server configuration.
- [src/Financial_Agent/mcp_servers/servers/](src/Financial_Agent/mcp_servers/servers/) for local MCP server implementations.
- [src/Financial_Agent/subagents/subagents.py](src/Financial_Agent/subagents/subagents.py) for subagent definitions.
- The repository's skills directory for Skill instructions.
- The memories and workspaces directories for local data and generated files.

---

## 2. Quickstart

### 2.1 Prerequisites and configuration

- Python 3.11 or later.
- uv for dependency and environment management.

Install the Python dependencies:

```bash
uv sync
```

Create a .env file in the repository root and provide the required model settings:

```dotenv
TOKENHUB_API_KEY=your-tokenhub-api-key
LLM_MODEL=deepseek/deepseek-flash
LLM_BASE_URL=https://tokenhub.tencentmaas.com/v1
```

The application requires TOKENHUB_API_KEY, LLM_MODEL, and LLM_BASE_URL (Tencent Cloud TokenHub; get a key at https://console.tencentcloud.com/tokenhub/apikey). TAVILY_API_KEY is optional for the web_search tool (powered by Tavily). Legacy QWEN_MODEL/QWEN_API/QWEN_URL variables still work as a fallback. Do not commit the .env file.

Some MCP servers are launched as separate processes. Install or configure their packages before using the corresponding tools. If external MCP services are unavailable, the local application may still start with reduced tool availability, depending on connection errors and the configured servers.

### 2.2 Run the application

#### 2.2.1 Default single-turn example

With no arguments, the CLI sends a default greeting to the agent:

```bash
uv run main.py
```

#### 2.2.2 Send a custom prompt

Use --run (or -r) to send one prompt:

```bash
uv run main.py --run "Summarize the latest annual report for a company."
uv run main.py -r "Explain how a stop-loss rule works."
```

This mode is useful for a quick smoke test, scripts, or a single request.

#### 2.2.3 Start an interactive conversation

Use --interactive (or -i) for a multi-turn command-line session:

```bash
uv run main.py --interactive
```

Interactive commands:

- Enter a prompt and press Enter to send it.
- Enter help to display available commands.
- Enter exit, quit, or q to leave the session.
- Enter node to toggle node output in debug mode.

### 2.3 Isolated conversations

Use --conversation (or -c) to select a named conversation history:

```bash
uv run main.py --run "Hello" --conversation learner_alex
uv run main.py --interactive --conversation learner_sam
```

Each name maps to a separate conversation-history file under memories. This is useful for demonstrations with multiple learners or independent sessions.

The example history is stored in memories/conversation_history_example.json. Start an interactive session with that history by using:

```bash
uv run main.py --interactive --conversation example
```

The sample history is a fixture for exploring the conversation-history feature. It retains the original Chinese-language example conversation.

### 2.4 Debug mode

Add --debug to show additional execution information:

```bash
uv run main.py --debug
uv run main.py --run "Explain the current tool flow." --debug
uv run main.py --interactive --debug
```

Debug output includes LangGraph node activity and additional tool or intermediate-step details.

### 2.5 Call the Python API

#### 2.5.1 Import and basic use

The package exports the two REPL entry points:

```python
from Financial_Agent import run_interactive_mode, run_single_chat

run_single_chat(
    prompt="Explain how this agent uses tools.",
    debug=False,
    conversation_name="lesson_1",
)

run_interactive_mode(
    debug=False,
    conversation_name="lesson_2",
)
```

#### 2.5.2 Method details

The single-turn function accepts one prompt and returns None:

```python
run_single_chat(
    prompt="Review the sample company profile.",
    debug=True,
    conversation_name="company_demo",
)
```

- prompt is the user request.
- debug enables additional execution details.
- conversation_name selects an isolated conversation history. If omitted, the default history is used.

The interactive function accepts the debug and conversation settings:

```python
run_interactive_mode(
    debug=True,
    conversation_name="interactive_demo",
)
```

Available interactive commands are help, exit, quit, q, and node. The node toggle is intended for debug sessions.

#### 2.5.3 Parameter comparison

| Parameter | run_single_chat | run_interactive_mode | Description |
| --- | --- | --- | --- |
| prompt | Required | Not used | The single-turn user request |
| debug | Optional | Optional | Enables additional execution details |
| conversation_name | Optional | Optional | Selects an isolated conversation history |
| Return value | None | None | Both functions print/stream the interaction |

---

## 3. Extending the application

### 3.1 Memory and conversation history

The application reads local text files in memories as agent memory and stores conversation histories in JSON files.

#### 3.1.1 Storage locations

```text
memories/
├── conversation_history.json
├── conversation_history_example.json
├── user_profile.txt
└── preferences.txt
```

The profile and preferences files above are examples of user-created memory files. The application loads .txt memory files found in memories. Conversation histories use separate JSON files.

#### 3.1.2 Add a memory file

Create a text file such as memories/user_profile.txt:

```text
Name: Alex Morgan
Organization: Example Capital
Role: Research analyst
```

The agent's file tools can access the virtual /memories/ route. For example, a file-writing tool call can target /memories/user_profile.txt.

#### 3.1.3 Read memory

At initialization, the application passes the conversation history file and the discovered .txt memory files to the Deep Agent. Conversation history is also managed by the REPL processor.

#### 3.1.4 Good practices

- Use descriptive filenames and structured text.
- Review and update facts that may become stale.
- Avoid storing secrets or unnecessary personal data in plain-text files.
- Keep different learners' records in separate files or conversation names.

### 3.2 Tools

Tools are functions that the agent can call to retrieve information or perform an operation.

#### 3.2.1 Add a native tool

Add an annotated function to src/Financial_Agent/tools/tools.py. The registry discovers decorated tools in that module.

```python
from langchain.tools import tool

@tool
def summarize_company(company_name: str) -> str:
    """Return a short summary for a company.

    Args:
        company_name: The company to summarize.
    """
    return f"Summary requested for {company_name}."
```

Replace the example body with a real implementation before using it for operational work.

#### 3.2.2 Tool conventions

- Use the LangChain tool decorator.
- Give functions and parameters descriptive names and type annotations.
- Write docstrings that explain the tool's purpose and arguments.
- Keep outputs explicit and useful to the agent.
- Validate inputs and handle external-service failures.

#### 3.2.3 Registration

The native-tool registry scans the tools module and caches discovered tools. Restart the agent after editing tool definitions so the running process picks up changes.

#### 3.2.4 Tool approvals

The interrupt configuration is defined in src/Financial_Agent/core/agent.py (with native-tool defaults in src/Financial_Agent/tools/registry.py) and can be adjusted for each tool. Read-only tools (web_search, database_search, file reads/listing) and write_file run without an approval interrupt, so parallel tool batches are never stalled by a read-only approval. The state-changing tools edit_file and mkdir require decisions, with a path-scoped whitelist: edit_file calls whose target is under /workspace/ (regenerable agent output) are auto-approved by the stream processor, while /memories/, /skills/ and project files keep human review; EDIT_FILE_REVIEW=false disables all edit_file review for unattended runs. Review this configuration before using the application in a new environment.

### 3.3 Skills

A Skill is a folder containing a SKILL.md file with metadata and instructions. DeepAgents loads Skills from the configured skills directory and uses their descriptions and instructions to guide relevant work.

#### 3.3.1 Create a Skill

Create a folder and a SKILL.md file:

```bash
mkdir -p skills/company-brief
```

Then add skills/company-brief/SKILL.md.

#### 3.3.2 Skill file format

The file uses YAML front matter followed by Markdown instructions:

```markdown
---
name: company-brief
description: Create a concise company overview using available company research tools.
---

## Workflow

1. Retrieve the company's public profile.
2. Review available financial information.
3. Identify relevant market context.
4. Separate sourced facts from analysis.

## Output format

Include:
- Company overview
- Key financial indicators
- Market context
- Sources and data limitations
```

#### 3.3.3 Use a Skill

Ask the agent for a task that matches the Skill description. For example:

```text
Prepare a concise overview of Apple, including its business segments, recent financial performance, and key sources.
```

The DeepAgents Skill middleware makes relevant Skill instructions available to the agent. The agent's behavior depends on the Skill definition, available tools, and the request.

#### 3.3.4 Good practices

- Give each Skill a focused name and description.
- Write concrete steps and define expected outputs.
- List the tools or data sources the workflow expects.
- State source and uncertainty requirements where relevant.
- Keep instructions current with the tools available in this repository.

### 3.4 Model Context Protocol (MCP)

MCP lets the application connect to external tool servers through a common client protocol. This repository configures MCP servers in src/Financial_Agent/mcp_servers/mcp.py and loads their tools through the MCP manager and adapter.

The implementation handles the three MCP capability categories: **Tools**, **Resources**, and **Prompts**. Tools are exposed to the agent for calls. Resource metadata and prompt information are collected for the generated system prompt. Server availability depends on the configured process and its dependencies.

#### 3.4.1 MCP integration layout

```text
src/Financial_Agent/mcp_servers/
├── mcp.py
├── manager.py
├── mcp_resources_prompts.py
├── adapter.py
├── interceptors.py
└── servers/
    └── yahoo_finance_server.py
```

#### 3.4.2 Configure an MCP server

The active configuration uses stdio transport:

```python
import os
from pathlib import Path

MCP_SERVERS_CONFIG = {
    "yahoo_finance": {
        "command": os.sys.executable,
        "args": [str(Path(__file__).parent / "servers" / "yahoo_finance_server.py")],
        "transport": "stdio",
    },
}
```

The Yahoo Finance server is local and depends on the `yfinance` Python package (no API key required). With `TIINGO_API_KEY` configured in `.env`, it also uses the Tiingo API as a fallback when Yahoo rate-limits. Each configured command and package must be available in the environment.

#### 3.4.3 Tools, Resources, and Prompts

| MCP capability | What it represents | How this application uses it |
| --- | --- | --- |
| Tools | Callable operations with schemas | Loads them as agent tools, with server-prefixed names |
| Resources | Data addressed by a URI | Collects resource metadata for agent context |
| Prompts | Reusable prompt templates | Collects prompt descriptions and available prompt content |

The local Yahoo Finance server demonstrates all three categories:

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Yahoo Finance Data Server")

@mcp.resource("market://indices")
def get_market_indices() -> str:
    """Return a summary of major US market indices."""
    return "S&P 500, Dow Jones, and Nasdaq index levels."

@mcp.tool()
def get_stock_quote(symbol: str) -> str:
    """Retrieve the current stock quote for a given ticker symbol."""
    return f"Quote for {symbol}: price and change data."

@mcp.prompt()
def instruction_manual() -> str:
    """Explain the Yahoo Finance MCP server and its operating procedure."""
    return "Use ticker symbols (e.g., AAPL) and present data with units and context."
```

See [src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py](src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py) for the working server implementation. It uses the yfinance library to retrieve real overseas stock-market data, and automatically falls back to the Tiingo API when Yahoo Finance is rate-limited (requires `TIINGO_API_KEY` in `.env`).

#### 3.4.4 Resources and Prompts

| Feature | Resources | Prompts |
| --- | --- | --- |
| Purpose | Provide data identified by a URI | Provide reusable instructions or templates |
| Example | account://status | instruction_manual |
| Application behavior | Resource metadata is collected for the generated system prompt | Prompt descriptions and content are collected for the generated system prompt |

#### 3.4.5 MCP error handling

The MCP manager and interceptors provide tool loading, caching, progress callbacks, and error handling. External server launch failures can still prevent that server's capabilities from being available. Check the process command, package installation, and server output when troubleshooting.

### 3.5 Specialized subagents and A2A scope

Subagents are specialized agents configured for delegation within this application. Their definitions are registered with the local subagent registry and passed to DeepAgents when the main agent is created.

The application does **not** expose independently discoverable remote subagents or A2A task endpoints. Work through [agent_protocol_tutorial.ipynb](agent_protocol_tutorial.ipynb) for hands-on MCP and Skill exercises, plus a standalone classroom exchange using the A2A 0.3.0 Agent Card and JSON-RPC `message/send` shapes. The notebook peer is separate from the application's in-process delegation mechanism.

Open the notebook from the repository root with JupyterLab:

```bash
uv run --with jupyterlab --with ipykernel jupyter lab agent_protocol_tutorial.ipynb
```

Select the project's Python 3.11+ environment as its kernel. The A2A example uses loopback HTTP and makes no external request. The MCP example launches the local gold server and shows simulated prices in CNY per gram. It does not change the simulated account.

#### 3.5.1 Define a subagent

Add a decorated definition in src/Financial_Agent/subagents/subagents.py. The decorator requires a name, description, and model configuration:

```python
import os

from Financial_Agent.subagents.registry import subagent

@subagent(
    name="company-analyst",
    description="Reviews company information and prepares a concise analysis.",
    model_config={
        **_MODEL_CONFIG,  # Shared Config-resolved LLM settings.
        "temperature": 0.2,
    },
    system_prompt="You are a careful company research analyst. Cite available evidence.",
    skills=["analyze-company"],
    tools=["get_company_profile", "database_search"],
)
def company_analyst():
    """Configuration marker for a specialized subagent."""
    pass
```

The decorated function is a configuration marker. The registry reads its attached configuration and DeepAgents creates the runtime subagent.

#### 3.5.2 Delegation

The main agent can delegate a suitable task through DeepAgents' task mechanism when a registered subagent is available. The exact tool-call schema is managed by DeepAgents. The repository does not define an A2A network call or remote agent transport.

#### 3.5.3 Good practices

- Give each subagent a narrow area of responsibility.
- Provide only the tools and Skills it needs.
- Use a clear system prompt and appropriate model settings.
- Keep external service credentials in environment variables.

---

## 4. Architecture

### 4.1 Main components

#### 4.1.1 Agent setup

[src/Financial_Agent/core/agent.py](src/Financial_Agent/core/agent.py) defines setup_agent(), which:

- Ensures expected directories exist.
- Validates required model credentials.
- Creates the file-system backend and virtual routes.
- Collects native tools, MCP tools, and subagent definitions.
- Loads local memory files and Skills.
- Configures tool interrupts and a LangGraph checkpointer.
- Creates the Deep Agent with a ChatOpenAI-compatible model configuration.

#### 4.1.2 Configuration

[src/Financial_Agent/config.py](src/Financial_Agent/config.py) provides path helpers, credential validation, agent metadata, and system-prompt generation. Required model configuration is read from TOKENHUB_API_KEY, LLM_MODEL, and LLM_BASE_URL (legacy QWEN_* variables fall back). The optional custom prompt is supplied through CUSTOM_SYSTEM_PROMPT.

#### 4.1.3 Native tools

The tools package contains native tool definitions, tool discovery, interrupt configuration, and the MCP tool list. Native tools in tools.py are discovered by the registry. MCP tools are loaded by the MCP manager and adapted for the agent.

#### 4.1.4 MCP integration

- mcp.py defines server process configurations.
- manager.py owns MCP client sessions, tool loading, and metadata retrieval.
- adapter.py converts MCP tools to the format used by the agent.
- mcp_resources_prompts.py builds context from discovered MCP capabilities.
- interceptors.py provides shared handling for tool calls and progress.

#### 4.1.5 Subagents

The subagents package defines the @subagent decorator, discovers definitions, and converts them into DeepAgents subagent configurations. The registry is local to this application.

#### 4.1.6 Command-line interface

The repl package provides single-turn and interactive modes, streaming processing, user-facing output, execution logging, and tool-interrupt handling. main.py parses CLI arguments and calls the REPL functions.

### 4.2 Request flow

```text
User prompt
    |
    v
main.py
    |
    v
run_single_chat() or run_interactive_mode()
    |
    v
setup_agent()
    ├── Validate credentials and prepare paths
    ├── Load native tools and MCP tools
    ├── Load local memory files and Skills
    ├── Register local subagents
    └── Configure backend, interrupts, and checkpointer
    |
    v
Deep Agent processes the request
    ├── Selects relevant instructions and tools
    ├── Performs reasoning and tool calls
    ├── Delegates to a configured subagent when appropriate
    └── Produces a response
    |
    v
processor.py streams and records the interaction
    |
    v
Conversation history is saved under memories/
```

### 4.3 Virtual file-system routes

The backend maps selected virtual paths to repository directories:

| Virtual path | Repository location |
| --- | --- |
| /skills/ | skills/ |
| /memories/ | memories/ |
| /workspace/ | workspaces/ |
| /tools/ | src/Financial_Agent/tools/ |
| /mcp_servers/ | src/Financial_Agent/mcp_servers/ |

The default file-system backend is rooted at the repository. The routes constrain how the Deep Agent's file tools address these directories.

### 4.4 Credentials and tool approvals

#### Required credentials

The application checks these environment variables before creating the model:

- TOKENHUB_API_KEY
- LLM_MODEL
- LLM_BASE_URL

TAVILY_API_KEY is optional and is used by the Tavily-backed web_search tool.

#### Tool approvals

The interrupt configuration lives in core/agent.py (with native-tool defaults in tools/registry.py). It defines which tools require an approve, edit, or reject decision and which tools run without an interrupt. Read-only tools run without interrupts. edit_file approval is path-scoped: edits under /workspace/ are auto-approved (regenerable output), other paths keep review; EDIT_FILE_REVIEW=false disables all edit_file review for unattended runs. mkdir always requires approval. Review the configuration in the source before changing the tools or using them in a different environment.

---

## 5. Advanced usage

### 5.1 Customize the system prompt

Set CUSTOM_SYSTEM_PROMPT in .env to append project-specific guidance to the generated system prompt:

```dotenv
CUSTOM_SYSTEM_PROMPT=You are a research assistant for an international investment team. Separate verified facts from analysis.
```

### 5.2 Integrate an external data source

A native tool can call an external service. Add the implementation to tools.py and declare the required dependency in the project configuration:

```python
import json
import requests
from langchain.tools import tool

@tool
def query_external_api(endpoint: str) -> str:
    """Fetch JSON data from an approved API endpoint."""
    response = requests.get(endpoint, timeout=20)
    response.raise_for_status()
    return json.dumps(response.json(), ensure_ascii=False)
```

Use a fixed or allow-listed endpoint in production. Add authentication and input validation as required by the service.

### 5.3 Delegate to specialized agents

The main agent can delegate subtasks to configured local subagents through DeepAgents. This is useful when a task has separable work, such as research followed by drafting. It remains internal delegation and does not provide protocol-level A2A interoperability.

### 5.4 Performance considerations

- MCP tool metadata and tools are cached by the manager for a limited period.
- Tool calls and agent responses are streamed through the REPL processor.
- External server startup, model latency, and network availability affect response time.
- Keep Skills, tool descriptions, and subagent prompts focused.

### 5.5 Operational practices

- Store credentials in environment variables and keep .env out of version control.
- Validate user input in tools that perform external calls or mutate state.
- Avoid logging credentials or sensitive user data.
- Review tool interrupt settings for operations that change data.
- Treat the included gold and stock examples as simulations.

---

## 6. FAQ

### 6.1 How do I use a different model provider?

The agent is initialized with LangChain's ChatOpenAI integration. Configure TOKENHUB_API_KEY, LLM_MODEL, and LLM_BASE_URL (defaults: Tencent Cloud TokenHub with deepseek/deepseek-flash) or any provider that offers a compatible API. A provider requiring a different client may need changes in core/agent.py.

### 6.2 How do I inspect agent execution?

Start the CLI with --debug:

```bash
uv run main.py --interactive --debug
```

The processor can show additional node and tool-call details.

### 6.3 Where is conversation history stored?

History files are stored under memories:

- Default conversation: memories/conversation_history.json
- Named conversation: memories/conversation_history_NAME.json

### 6.4 How do I clear a conversation?

Remove the matching conversation-history JSON file under memories. The next run will start a new history for that conversation name.

### 6.5 Which models are supported?

The current implementation uses ChatOpenAI and expects an OpenAI-compatible chat-completions endpoint. The default environment-variable names reference Qwen, but compatible providers can be configured with the appropriate model name, key, and base URL.

---

## Validation

This checkout does not currently include a tests directory. To verify Python syntax after changes, run:

```bash
uv run python -m compileall src main.py
```

The project includes pytest as a development dependency, so pytest can be used when tests are added:

```bash
uv run pytest
```

A live agent run requires valid model credentials. The Yahoo Finance MCP server requires the `yfinance` Python package; setting `TIINGO_API_KEY` in `.env` enables its Tiingo fallback for rate-limit resilience.



