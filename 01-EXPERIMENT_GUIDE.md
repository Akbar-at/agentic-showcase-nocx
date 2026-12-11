# Experiment Operation Manual — Financial Agent

This manual explains how to start and run the Financial Agent project, how to
test each core module (MCP, Skills, SubAgents) in isolation, and how to combine
them in end-to-end scenarios.

> **Prerequisite:** Complete the environment setup in
> [CONDA_SETUP_GUIDE.md](CONDA_SETUP_GUIDE.md) first. The project must be
> installed in editable mode (`pip install -e .`) and the `.env` file must
> contain valid `TOKENHUB_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, and
> `TAVILY_API_KEY` entries.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Startup and Run Modes](#2-startup-and-run-modes)
3. [Module A — MCP Standalone Testing](#3-module-a--mcp-standalone-testing)
4. [Module B — Skills Standalone Testing](#4-module-b--skills-standalone-testing)
5. [Module C — SubAgents Standalone Testing](#5-module-c--subagents-standalone-testing)
6. [End-to-End Integration Scenarios](#6-end-to-end-integration-scenarios)
7. [Debugging and Troubleshooting](#7-debugging-and-troubleshooting)

---

## 1. Project Overview

The Financial Agent is built on **DeepAgents** and integrates four pillars:

| Pillar | Location | Role |
| --- | --- | --- |
| **Native Tools** | `src/Financial_Agent/tools/tools.py` | Built-in capabilities: `web_search` (Tavily), `database_search`, `get_company_profile`, `get_weather`, `read_mcp_resource`, `generate_image`. |
| **MCP Servers** | `src/Financial_Agent/mcp_servers/` | External tool servers discovered at runtime. Currently configured: `yahoo_finance` (overseas stock data via `yfinance`, with an automatic Tiingo fallback when Yahoo rate-limits; Tiingo requires `TIINGO_API_KEY` in `.env`). |
| **Skills** | `skills/` | Markdown instruction sets (`SKILL.md`) that guide the agent's workflow for specific task types. 8 skills available. |
| **SubAgents** | `src/Financial_Agent/subagents/subagents.py` | Specialist agents the main agent can delegate to: `writer-agent`, `tool-writer-agent`, `image-generator-agent`. |

The agent combines all four at startup:

```
main.py
  └─ setup_agent()
       ├─ NATIVE_TOOLS      (6 tools from tools.py)
       ├─ MCP_TOOLS         (discovered from yahoo_finance server)
       ├─ Skills            (loaded from skills/ directory)
       └─ SubAgents         (3 specialists from subagents.py)
```

### Quick architecture map

```
User Prompt
    │
    ▼
┌─────────────────────────────────────────┐
│            Deep Agent (main)             │
│  ┌──────────┐  ┌──────────┐  ┌────────┐ │
│  │ Native   │  │   MCP    │  │ Skills │ │
│  │ Tools    │  │  Tools   │  │ (guide)│ │
│  └──────────┘  └──────────┘  └────────┘ │
│         │           │                    │
│         ▼           ▼                    │
│   web_search    yahoo_finance_*          │
│   database_*    get_stock_quote          │
│   get_company   get_stock_history        │
│   generate_img  get_company_info         │
│                 get_financial_statements  │
│                 get_market_summary       │
│                                          │
│  ┌─────────────────────────────────────┐ │
│  │          SubAgents (delegate)       │ │
│  │  writer-agent  tool-writer-agent    │ │
│  │  image-generator-agent              │ │
│  └─────────────────────────────────────┘ │
└─────────────────────────────────────────┘
```

---

## 2. Startup and Run Modes

### 2.1 Verify the environment

Before running, confirm the package loads from the correct location and the
credentials are read:

```bash
# From the project root, with your Conda env activated:
conda activate financial-agent

python -c "
import sys
sys.path.insert(0, 'src')
from Financial_Agent.config import Config
print('Package OK')
print('Tavily key:', Config.get_tavily_api_key()[:10] + '...' if Config.get_tavily_api_key() else 'NOT SET')
cred = Config.validate_credentials()
print('Credentials valid:', cred['valid'])
"
```

**Expected output:**

```text
Package OK
Tavily key: tvly-2Oxpz...
Credentials valid: True
```

### 2.2 Run modes

The project entry point is `main.py`. It supports four argument combinations:

| Mode | Command | Description |
| --- | --- | --- |
| Default (smoke test) | `python main.py` | Runs a single `"Hello"` prompt. Fastest way to check the setup. |
| Single-turn | `python main.py -r "your prompt"` | Runs one prompt and exits. |
| Single-turn + debug | `python main.py -r "your prompt" --debug` | Shows node-level execution details. |
| Interactive REPL | `python main.py -i` | Multi-turn conversation. Type `help` for commands, `exit` to quit. |
| Named conversation | `python main.py -i -c research` | Isolates conversation history under the name `research`. |

#### Smoke test

```bash
python main.py
```

**Expected:** The logs show credential validation, MCP tool discovery
(`Discovered 5 MCP tools`), native tool loading (`Loaded 6 native tool(s)`),
and the agent's response to `"Hello"`.

#### Single-turn with a real task

```bash
python main.py -r "Search the web for the latest Apple stock news and summarize it"
```

#### Interactive session

```bash
python main.py -i -c experiment1
```

In the REPL:

```text
You: What tools do you have available?
You: Use the Yahoo Finance MCP to get a quote for AAPL
You: exit
```

### 2.3 Startup sequence explained

When `setup_agent()` runs, the following happens in order:

1. **Load `.env`** — environment variables are read.
2. **Validate credentials** — checks `TOKENHUB_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`.
3. **Initialize MCP client** — spawns the `yahoo_finance` server subprocess
   and discovers its tools, resources, and prompts.
4. **Collect native tools** — scans `tools.py` for `@tool`-decorated functions.
5. **Collect SubAgents** — scans `subagents.py` for `@subagent`-decorated
   functions.
6. **Load Skills** — reads `SKILL.md` files from the `skills/` directory.
7. **Create the Deep Agent** — assembles the LLM, tools, skills, subagents,
   and interrupt configuration into a runnable agent.

If any step fails, the error message identifies the problematic module.

---

## 3. Module A — MCP Standalone Testing

The MCP module provides external tools through a server subprocess. The
configured server is `yahoo_finance`, built on the `yfinance` library.

### 3.1 Inspect the MCP configuration

```bash
python -c "
import sys
sys.path.insert(0, 'src')
from Financial_Agent.mcp_servers.mcp import MCP_SERVERS_CONFIG
import json
print(json.dumps(MCP_SERVERS_CONFIG, indent=2, default=str))
"
```

**Expected output:**

```json
{
  "yahoo_finance": {
    "command": "<python-path>",
    "args": ["<project>/src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py"],
    "transport": "stdio"
  }
}
```

### 3.2 Test the server standalone

Verify the Yahoo Finance server starts and registers its tools without
launching the full agent:

```bash
python -c "
import sys
sys.path.insert(0, 'src')
import asyncio
from Financial_Agent.mcp_servers.servers.yahoo_finance_server import mcp as server

async def inspect():
    tools = await server.list_tools()
    print('Registered tools:')
    for t in tools:
        print(f'  - {t.name}: {t.description[:80]}')

asyncio.run(inspect())
"
```

**Expected output:**

```text
Registered tools:
  - get_stock_quote: Get the latest quote for a stock symbol...
  - get_stock_history: Get historical price data for a stock symbol...
  - get_company_info: Get company information for a stock symbol...
  - get_financial_statements: Get financial statements for a stock symbol...
  - get_market_summary: Get a summary of major market indices...
```

### 3.3 Test MCP tool discovery through the manager

The `MCPToolsManager` connects to the server subprocess and discovers tools.
This test mirrors what the agent does at startup:

```bash
python -c "
import sys, asyncio
sys.path.insert(0, 'src')
from Financial_Agent.mcp_servers.manager import MCPToolsManager

async def test():
    mgr = MCPToolsManager()
    tools = await mgr.get_tools()
    print(f'Discovered {len(tools)} MCP tools:')
    for t in tools:
        print(f'  - {t.name}')
    await mgr.close()

asyncio.run(test())
"
```

**Expected:** The manager connects to the `yahoo_finance` server, discovers
5 tools (prefixed with `yahoo_finance_`), and prints each name.

  - ```
    2026-12-XX 14:00:05,118 - Financial_Agent.mcp_servers.manager - INFO - Initializing MCP client
    2026-12-XX 14:00:05,118 - Financial_Agent.mcp_servers.manager - INFO - Loading tools from all configured MCP servers
    2026-12-XX 14:00:06,646 - Financial_Agent.mcp_servers.manager - INFO - Discovered 5 MCP tools for all
    Discovered 5 MCP tools:
    
      - yahoo_finance_get_stock_quote
      - yahoo_finance_get_stock_history
      - yahoo_finance_get_company_info
      - yahoo_finance_get_financial_statements
      - yahoo_finance_get_market_summary
    ```

### 3.4 Test MCP resources and prompts

```bash
python -c "
import sys, asyncio
sys.path.insert(0, 'src')
from Financial_Agent.mcp_servers.manager import MCPToolsManager

async def test():
    mgr = MCPToolsManager()
    resources = await mgr.get_resources_info()
    print('Resources:')
    for r in resources:
        print(f'  - {r.uri}: {r.name}')

    prompts = await mgr.get_prompts_info()
    print('Prompts:')
    for p in prompts:
        print(f'  - {p.name}: {p.description[:60]}')
    await mgr.close()

asyncio.run(test())
"
```

**Expected:** 1 resource (`market://indices`) and 1 prompt
(`instruction_manual`).

```
2026-12-XX 14:01:25,260 - Financial_Agent.mcp_servers.manager - INFO - Initializing MCP client
2026-12-XX 14:01:32,151 - Financial_Agent.mcp_servers.manager - INFO - Discovered 1 MCP resources for resources:all
Resources:
  - market://indices:
2026-12-XX 14:01:33,702 - Financial_Agent.mcp_servers.manager - INFO - Discovered 1 MCP prompts for prompts:all
Prompts:
  - yahoo_finance:instruction_manual: Usage guide provided by the yahoo_finance server.
```

### 3.5 Test a single MCP tool call

Call one MCP tool directly through the manager's client session:

```bash
python -c "
import sys, asyncio
sys.path.insert(0, 'src')
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from Financial_Agent.mcp_servers.mcp import MCP_SERVERS_CONFIG

async def test():
    client = MultiServerMCPClient(MCP_SERVERS_CONFIG, tool_name_prefix=True)
    async with client.session('yahoo_finance') as session:
        tools = await load_mcp_tools(session)
        tool_by_name = {t.name: t for t in tools}
        quote_tool = tool_by_name.get('get_stock_quote')
        if quote_tool:
            result = await quote_tool.ainvoke({'symbol': 'AAPL'})
            print('AAPL quote result:')
            print(result[:500])
        else:
            print('Tool not found')

asyncio.run(test())
"
```

**Expected:** A text result with the AAPL stock quote, or a graceful error
message if Yahoo Finance rate-limits the request and the Tiingo fallback has no data.

```
AAPL quote result:
[{'type': 'text', 'text': '--- Stock Quote [AAPL] ---\nLast price: 351.19 USD\nChange: -2.81 (-0.79%)\nPrevious close: 354.00 USD\nData source: Tiingo (IEX real-time fallback)', 'id': 'lc_cf16e233-f063-4db8-96d7-9d66dcc07c19'}]
```

### 3.6 Start the MCP server manually (for debugging)

You can run the server process directly to verify it boots:

```bash
python src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py
```

The server starts in stdio mode and waits for JSON-RPC messages. 

It is perfectly normal for the terminal to appear to "hang"—the server is simply waiting for you to send a JSON-RPC message via standard input (stdin).

You can test this by entering JSON messages directly into the **current terminal**. Please note, however, that the MCP protocol requires an initial `initialize` handshake; only after this is completed will subsequent requests, such as `tools/list` or `tools/call`, be accepted.

### Sending JSON messages directly in the current terminal

Keep the server running and paste the following JSON messages **one line at a time** (press Enter after each line):

**Step 1: Initialize handshake**

```
{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "manual-test", "version": "1.0"}}}
```

After sending, the server will return its capability information. **This step cannot be skipped.**

Reference output:

```
{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2025-11-25","capabilities":{"experimental":{},"prompts":{"listChanged":false},"resources":{"subscribe":false,"listChanged":false},"tools":{"listChanged":false}},"serverInfo":{"name":"Yahoo Finance Data Server","version":"1.25.0"}}}
```

**Step 2: Send an `initialized` notification**

```
{"jsonrpc": "2.0", "method": "notifications/initialized"}
```

This is a notification (with no `id`); the server will not send a response, but this step is required by the protocol.

**Step 3: List Tools**

```
{"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
```

Reference output:

```
[12/XX/26 14:14:19] INFO     Processing request of type      server.py:713
                             ListToolsRequest
{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"get_stock_quote","description":"\n    Retrieve the current stock quote for a given ticker symbol.\n\n    Data source: Yahoo Finance, with an automatic Tiingo fallback when\n    Yahoo is rate-limited or unavailable.\n\n    :param symbol: Stock ticker symbol, e.g. \"AAPL\" for Apple Inc.\n    ","inputSchema":{"properties":{"symbol":{"title":"Symbol","type":"string"}},"required":["symbol"],"title":"get_stock_quoteArguments","type":"object"},"outputSchema":{"properties":{"result":{"title":"Result","type":"string"}},"required":["result"],"title":"get_stock_quoteOutput","type":"object"}},{"name":"get_stock_history","description":"\n    Retrieve historical market data for a given ticker symbol.\n\n    Data source: Yahoo Finance, with an automatic Tiingo fallback (daily\n    interval only) when Yahoo is rate-limited or unavailable.\n\n    :param symbol: Stock ticker symbol, e.g. \"MSFT\" for Microsoft.\n    :param period: Time period. Valid options: \"1d\", \"5d\", \"1mo\", \"3mo\",\n        \"6mo\", \"1y\", \"2y\", \"5y\", \"10y\", \"ytd\", \"max\". Defaults to \"1mo\".\n    :param interval: Data interval. Valid options: \"1m\", \"2m\", \"5m\",\n        \"15m\", \"30m\", \"60m\", \"90m\", \"1h\", \"1d\", \"5d\", \"1wk\", \"1mo\",\n        \"3mo\". Defaults to \"1d\".\n    ","inputSchema":{"properties":{"symbol":{"title":"Symbol","type":"string"},"period":{"default":"1mo","title":"Period","type":"string"},"interval":{"default":"1d","title":"Interval","type":"string"}},"required":["symbol"],"title":"get_stock_historyArguments","type":"object"},"outputSchema":{"properties":{"result":{"title":"Result","type":"string"}},"required":["result"],"title":"get_stock_historyOutput","type":"object"}},{"name":"get_company_info","description":"\n    Retrieve company profile information for a given ticker symbol.\n\n    Data source: Yahoo Finance, with an automatic Tiingo fallback when\n    Yahoo is rate-limited or unavailable.\n\n    :param symbol: Stock ticker symbol, e.g. \"GOOGL\" for Alphabet Inc.\n    ","inputSchema":{"properties":{"symbol":{"title":"Symbol","type":"string"}},"required":["symbol"],"title":"get_company_infoArguments","type":"object"},"outputSchema":{"properties":{"result":{"title":"Result","type":"string"}},"required":["result"],"title":"get_company_infoOutput","type":"object"}},{"name":"get_financial_statements","description":"\n    Retrieve financial statements for a given ticker symbol.\n\n    Data source: Yahoo Finance only. Tiingo's free tier does not provide\n    fundamentals, so no fallback is applied for this tool.\n\n    :param symbol: Stock ticker symbol, e.g. \"AMZN\" for Amazon.\n    :param report_type: Type of financial statement. Valid options:\n        \"income\" (income statement), \"balance\" (balance sheet),\n        \"cashflow\" (cash flow statement). Defaults to \"income\".\n    ","inputSchema":{"properties":{"symbol":{"title":"Symbol","type":"string"},"report_type":{"default":"income","title":"Report Type","type":"string"}},"required":["symbol"],"title":"get_financial_statementsArguments","type":"object"},"outputSchema":{"properties":{"result":{"title":"Result","type":"string"}},"required":["result"],"title":"get_financial_statementsOutput","type":"object"}},{"name":"get_market_summary","description":"\n    Return a summary of major US market indices (S&P 500, Dow Jones, Nasdaq).\n\n    This tool provides a quick overview of the broad US stock market.\n    ","inputSchema":{"properties":{},"title":"get_market_summaryArguments","type":"object"},"outputSchema":{"properties":{"result":{"title":"Result","type":"string"}},"required":["result"],"title":"get_market_summaryOutput","type":"object"}}]}}
```

You should be able to see `get_stock_quote` appear in the list of returned tools.

**Step 4: Call the tool to get a quote for AAPL**

json

```
{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_stock_quote", "arguments": {"symbol": "AAPL"}}}
```

Reference output:

```
[12/02/26 14:16:27] INFO     Processing request of type CallToolRequest                                                          server.py:713
{"jsonrpc":"2.0","id":3,"result":{"content":[{"type":"text","text":"--- Stock Quote [AAPL] ---\nLast price: 351.19 USD\nChange: -2.81 (-0.79%)\nPrevious close: 354.00 USD\nData source: Tiingo (IEX real-time fallback)"}],"structuredContent":{"result":"--- Stock Quote [AAPL] ---\nLast price: 351.19 USD\nChange: -2.81 (-0.79%)\nPrevious close: 354.00 USD\nData source: Tiingo (IEX real-time fallback)"},"isError":false}}
```

At this point, you will receive the actual quote results (or a rate-limit notification from Yahoo), which will be consistent with what you observed during your earlier testing via the LangChain client.

#### A More Recommended Approach

While it is possible to type JSON directly into the terminal, it is easy to run into errors due to formatting mistakes—such as a missing bracket or an extra line break. A more reliable approach is to:

**Using MCP Inspector (for visualization):** Open a separate Anaconda terminal and run `npx @modelcontextprotocol/inspector python src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py`. It will automatically handle the handshake and provide a web-based interface where you can input parameters and trigger tools by clicking buttons—making the process much more intuitive.

input:  

activate your virtual environment financial-agent and enter to your FinancialAgent code path，input npx command as following

```
(financial-agent) PS D:\AgentProjects\CodeProject-demo\FinancialAgent> npx @modelcontextprotocol/inspector python src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py
```

Reference output: input y to proceed

```
Need to install the following packages:
@modelcontextprotocol/inspector@2.13.0
Ok to proceed? (y) y
Starting MCP inspector...

MCP Inspector Web is up and running at:
   http://127.0.0.1:6274?MCP_INSPECTOR_API_TOKEN=7adb406d19768fdde85a13226c24d2a25e3cc1b9cbff320a01e119195adb43ad

   Sandbox (MCP Apps): http://127.0.0.1:6275/sandbox

   Auth token: 7adb406d19768fdde85a13226c24d2a25e3cc1b9cbff320a01e119195adb43ad

   Secrets: OS keychain

Opening browser...
```

In the Opened browser, you can use Web UI to test MCP tools.


##### Important Reminder

Ensure that your server script does **not** use `print()` to output debugging information to `stdout`. When using the `stdio` transport mode, `stdout` must only contain valid JSON-RPC messages; any additional output from `print()` will corrupt the protocol stream, causing the client to fail during parsing. For debugging logs, please use the `logging` module to output to `stderr` instead.

Press
`Ctrl+C` to stop it. This confirms the server script itself has no import
or syntax errors.

### 3.7 Test the Tiingo fallback (rate-limit resilience)

The server uses Yahoo Finance as the primary source and falls back to the
Tiingo REST API when Yahoo rate-limits (HTTP 429) or fails. Tool signatures
and parameters do not change — the fallback is transparent to the caller.

**Prerequisite:** Set `TIINGO_API_KEY` in `.env` (free key at
https://www.tiingo.com/).

**Check the key is loaded by the server subprocess:**

```bash
python -c "
import sys
sys.path.insert(0, 'src')
import Financial_Agent.mcp_servers.servers.yahoo_finance_server as srv
key = srv._get_tiingo_key()
print('Tiingo key:', key[:8] + '...' if key else 'NOT CONFIGURED (fallback disabled)')
"
```

**Verify the fallback output format (works even without a real key, using
simulated data):**

```bash
python -c "
import sys, os
sys.path.insert(0, 'src')
os.environ['TIINGO_API_KEY'] = 'simulated'
import Financial_Agent.mcp_servers.servers.yahoo_finance_server as srv

# Simulate a Tiingo IEX response.
srv._tiingo_request = lambda path, params=None: (
    [{'ticker': 'aapl', 'last': 274.53, 'prevClose': 271.20}]
    if path == 'iex' else None
)
print(srv.get_stock_quote('AAPL'))
"
```

**Expected output:**

```text
--- Stock Quote [AAPL] ---
Last price: 274.53 USD
Change: +3.33 (+1.23%)
Previous close: 271.20 USD
Data source: Tiingo (IEX real-time fallback)
```

**Fallback coverage by tool:**

| Tool | Yahoo primary | Tiingo fallback | Fallback detail |
| --- | --- | --- | --- |
| `get_stock_quote` | Yes | Yes | IEX real-time first, then EOD close |
| `get_stock_history` | Yes | Yes (daily only) | Tiingo free tier provides EOD daily data |
| `get_company_info` | Yes | Yes | Tiingo company metadata (name, exchange, description) |
| `get_financial_statements` | Yes | No | Tiingo free tier has no fundamentals |
| `get_market_summary` | Yes | Yes | SPY/QQQ/DIA ETF proxies for the indices |

---

## 4. Module B — Skills Standalone Testing

Skills are Markdown instruction files (`SKILL.md`) in the `skills/` directory.
Each skill has a YAML front-matter block with `name` and `description` fields.
The DeepAgents framework loads them at agent startup.

### 4.1 List all skills

```bash
python -c "
import os
skills_dir = os.path.join(os.getcwd(), 'skills')
for d in sorted(os.listdir(skills_dir)):
    path = os.path.join(skills_dir, d, 'SKILL.md')
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as f:
            lines = f.readlines()
        name = desc = ''
        for line in lines:
            if line.startswith('name:'):
                name = line.split(':', 1)[1].strip()
            elif line.startswith('description:'):
                desc = line.split(':', 1)[1].strip()[:70]
                break
        print(f'  {name:30s} {desc}')
"
```

**Expected output (8 skills):**

```text
  analyze-company                 Analyze a company's profile, financial posit
  get-gold-price                  Retrieve current gold prices using the Yahoo
  gold-trading                    Combine macroeconomic context and gold-price
  industry-research-with-image    Guide for creating illustrated industry rese
  macro-economic-analysis         Query and interpret macroeconomic indicators
  write-memory                    Store user-provided preferences and non-sensi
  write-skill                     Guide for creating effective skills.
  write-tool                      Develop and register a Python tool for the De
```

### 4.2 Read a single skill's content

Inspect a specific skill's full instruction set:

```bash
python -c "
import os
path = os.path.join('skills', 'analyze-company', 'SKILL.md')
with open(path, encoding='utf-8') as f:
    print(f.read())
"
```

### 4.3 Validate skill front-matter format

Each `SKILL.md` must start with a valid YAML front-matter block. This check
verifies the format:

```bash
python -c "
import os, re
skills_dir = os.path.join(os.getcwd(), 'skills')
errors = []
for d in sorted(os.listdir(skills_dir)):
    path = os.path.join(skills_dir, d, 'SKILL.md')
    if not os.path.isfile(path):
        errors.append(f'{d}: SKILL.md not found')
        continue
    with open(path, encoding='utf-8') as f:
        content = f.read()
    m = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not m:
        errors.append(f'{d}: missing YAML front-matter')
        continue
    fm = m.group(1)
    if 'name:' not in fm:
        errors.append(f'{d}: missing name field')
    if 'description:' not in fm:
        errors.append(f'{d}: missing description field')

if errors:
    print('VALIDATION ERRORS:')
    for e in errors:
        print(f'  - {e}')
else:
    print('All skills valid: 8/8 passed front-matter check.')
"
```

**Expected:**

```text
All skills valid: 8/8 passed front-matter check.
```

### 4.4 Test skill loading through the agent

Verify that `setup_agent()` discovers the skills directory and loads the skill
files into the agent's context:

```bash
python -c "
import sys
sys.path.insert(0, 'src')
from Financial_Agent.config import Config
skills_dir = Config.get_skills_dir()
print('Skills directory:', skills_dir)
import os
count = len([d for d in os.listdir(skills_dir) if os.path.isfile(os.path.join(skills_dir, d, 'SKILL.md'))])
print(f'Skills found: {count}')
"
```

**Expected:** The Skills directory based on your own local path.

```
Skills directory: D:/AgentProjects/CodeProject-demo/FinancialAgent/./skills/
Skills found: 8
```

### 4.5 Skill-triggering prompt test

Run the agent with a prompt that matches a specific skill's trigger
description. The agent should follow the skill's workflow:

```bash
# Triggers the analyze-company skill
python main.py -r "Analyze the company Anthropic" --debug
```

```bash
# Triggers the get-gold-price skill (uses Yahoo Finance MCP)
python main.py -r "What is the current gold price?" --debug
```

Watch the debug logs for skill selection. The agent reads the skill
instructions and follows the documented workflow.

---

## 5. Module C — SubAgents Standalone Testing

SubAgents are specialist agents defined with the `@subagent` decorator in
`subagents/subagents.py`. The main agent delegates to them when a task matches
their description.

### 5.1 Discover all SubAgents

```bash
# used in Anaconda Powershell terminal
python -c "import sys; sys.path.insert(0,'src'); from Financial_Agent.subagents import get_all_subagents; subs=get_all_subagents(); print('Registered SubAgents: '+str(len(subs))); [print('  Name: '+s['name']+chr(10)+'    Description: '+s['description'][:800]+chr(10)+'    Dedicated tools: '+str([t.name for t in s.get('tools',[])])+chr(10)) for s in subs]"

# used in python file
python -c "
import sys
sys.path.insert(0, 'src')
from Financial_Agent.subagents import get_all_subagents

subs = get_all_subagents()
print(f'Registered SubAgents: {len(subs)}')
for s in subs:
    print(f'  Name: {s[\"name\"]}')
    print(f'    Description: {s[\"description\"][:80]}')
    tool_names = [t.name for t in s.get('tools', [])]
    print(f'    Dedicated tools: {tool_names}')
    print()
"
```

**Expected output:**

```text
Registered SubAgents: 3
  Name: writer-agent
    Description: writing from supplied material — draft an article or report...
    Dedicated tools: []

  Name: tool-writer-agent
    Description: Python tool development — create a Python function...
    Dedicated tools: []

  Name: image-generator-agent
    Description: image generation — turn a report topic into an academic...
    Dedicated tools: ['generate_image']
```

> **Note:** `writer-agent` and `tool-writer-agent` list `[]` for dedicated
> tools because their tools (`read_file`, `write_file`, etc.) are backend
> tools provided by DeepAgents and are resolved automatically. Only
> `image-generator-agent` has a native tool (`generate_image`) that needs
> explicit resolution.

### 5.2 Inspect a single SubAgent's configuration

```bash
# SubAgent's name: image-generator-agent、tool-writer-agent、writer-agent
python -c "
import sys
sys.path.insert(0, 'src')
from Financial_Agent.subagents import get_subagent_by_name
import json

s = get_subagent_by_name('image-generator-agent')  # tool-writer-agent、writer-agent
if s:
    config = {
        'name': s['name'],
        'description': s['description'][:1000],
        'system_prompt_length': len(s.get('system_prompt', '')),
        'tools': [t.name for t in s.get('tools', [])],
    }
    print(json.dumps(config, indent=2))
else:
    print('SubAgent not found')
"

```

### 5.3 Test SubAgent delegation

Run the agent with a prompt that should trigger delegation to a SubAgent:

```bash
# Should delegate to writer-agent
python main.py -r "Write a short 200-word summary about AI trends and save it to the workspace" --debug
```

```bash
# Should delegate to image-generator-agent (requires IMAGE_MODEL configured)
python main.py -r "Generate an illustration about AI Trending in recent 3years" --debug
```

In `--debug` mode, watch the logs for delegation messages. The main agent
identifies the matching SubAgent, delegates the task, and incorporates the
SubAgent's output into its final response.

---

## 6. End-to-End Integration Scenarios

These scenarios combine MCP tools, Skills, and SubAgents in a single agent run.

### Scenario 1: Company analysis (Native tools + Skill)

**Modules used:** `database_search`, `get_company_profile` (native tools) +
`analyze-company` skill.

**Command:**

```bash
python main.py -r "Analyze the company Anthropic. Check its financial data and company profile, then summarize the findings." --debug
```

**Expected flow:**

1. The agent matches the `analyze-company` skill.
2. It calls `database_search` to get financial data.
3. It calls `get_company_profile` to get company info.
4. It synthesizes the results into a summary.

### Scenario 2: Gold price with MCP + Skill

**Modules used:** `yahoo_finance` MCP server (`get_stock_quote`) +
`get-gold-price` skill.

**Command:**

```bash
python main.py -r "What is the current gold price? Use the Yahoo Finance server to get a quote for gold futures (symbol GC=F)." --debug
```

**Expected flow:**

1. The agent matches the `get-gold-price` skill.
2. It calls the MCP tool `yahoo_finance_get_stock_quote` with `symbol="GC=F"`.
3. If Yahoo Finance returns data, it reports the price.
4. If the call is rate-limited, the tool automatically falls back to Tiingo
   (when `TIINGO_API_KEY` is configured) and still returns data. Without a
   Tiingo key, the agent falls back to `web_search` (Tavily).

### Scenario 3: Web research + report writing (Native + MCP + SubAgent)

**Modules used:** `web_search` (Tavily native tool) + `yahoo_finance` MCP +
`writer-agent` SubAgent + `macro-economic-analysis` skill.

**Command:**

```bash
python main.py -r "Research the current state of the US stock market. Search the web for recent market news, get a market summary from Yahoo Finance, then write a 300-word report and save it to the workspace." --debug --conversation market-report
```

**Expected flow:**

1. The agent matches the `macro-economic-analysis` skill.
2. It calls `web_search` to find recent market news (Tavily).
3. It calls `yahoo_finance_get_market_summary` for index data.
4. It delegates the report writing to `writer-agent`.
5. The SubAgent drafts the report and saves it to the workspace.

### Scenario 4: Illustrated industry report (All modules)

**Modules used:** `web_search` + `yahoo_finance` MCP + `industry-research-with-image` skill + `image-generator-agent` SubAgent + `writer-agent` SubAgent.

**Command:**

```bash
python main.py -r "Create a brief illustrated industry research report on the electric vehicle sector. Search for recent EV industry news, get Tesla's stock data from Yahoo Finance, generate an infographic, and write the final report." --debug --conversation ev-report
```

**Expected flow:**

1. The agent matches the `industry-research-with-image` skill.
2. It calls `web_search` for EV industry news.
3. It calls `yahoo_finance_get_stock_quote` and `yahoo_finance_get_company_info` for Tesla.
4. It delegates image generation to `image-generator-agent` (calls `generate_image`).
5. It delegates report writing to `writer-agent`.
6. The final report references the generated image.

> **Note:** This scenario requires `IMAGE_MODEL` (TokenHub Seedream) and
> `TOKENHUB_API_KEY` to be configured in `.env`, and the Seedream model to be
> activated with quota in the TokenHub console.

### Scenario 5: Interactive multi-turn session

**Command:**

```bash
python main.py -i -c integration-test
```

**Suggested conversation:**

```text
You: What tools and skills do you have?
You: Get a stock quote for MSFT using the Yahoo Finance server
You: Search the web for recent Microsoft news
You: Write a short summary of what you found and save it
You: exit
```

**Command:**

```bash
python main.py -i -c ioh-report
```

**Suggested prompt:**

```
You are a think tank expert in the telecommunications industry. From the perspective of Indonesia's telecom operator, conduct a market insight analysis on AI token-based operations, integrating the specific circumstances of IOH (Indosat Ooredoo Hutchison). Based on the Five Perspectives and Three Definitions methodology for market insights—where the Five Perspectives form the core framework encompassing macro-environmental factors (analyzed via PEST to understand macro-level changes), industry trends, customer needs, competitive landscape, and internal strengths—providing a comprehensive view for corporate strategic planning; and the Three Definitions represent the strategic implementation phase based on these insights, including defining strategy, business model, and product offerings—enable precise execution from high-level strategy to operational deployment. Use the market-research-reports skill first: read /skills/market-research-reports/SKILL.md and follow its workflow. Deliver an English version of the report, saved to /workspace/.
```

This exercises tool discovery, MCP calls, web search, and SubAgent delegation
across multiple turns with shared conversation history.

---

## 7. Debugging and Troubleshooting

### 7.1 Enable debug mode

Add `--debug` to any command to see:

- Node-level execution details.
- Tool call inputs and outputs.
- SubAgent delegation messages.
- Interrupt prompts for tools that require review.

### 7.2 Common issues

| Issue | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError: Financial_Agent` | Package not installed in editable mode. | Run `python -m pip install -e .` from the project root. |
| `Credential validation failed` | Missing `TOKENHUB_API_KEY` / `LLM_MODEL` / `LLM_BASE_URL` in `.env`. | Edit `.env` and set the three required LLM variables. |
| MCP tools not discovered (0 tools) | `yahoo_finance` server subprocess failed to start. | Verify `yfinance` is installed: `python -c "import yfinance"`. Check that `python` resolves to the environment's interpreter. |
| `web_search` returns API error | Missing or invalid `TAVILY_API_KEY`. | Get a free key at https://www.tavily.com/ and set it in `.env`. |
| LLM returns HTTP 403 | Model API quota exhausted. | Check your provider dashboard or switch to a model with quota. |
| `yfinance` returns empty data or "Too Many Requests" | Yahoo Finance rate-limiting (common from some regions). | With `TIINGO_API_KEY` configured in `.env`, quotes, history, company info, and the market summary automatically fall back to Tiingo and still return data. Get a free key at https://www.tiingo.com/. Financial statements have no fallback (Yahoo only). |
| Tiingo fallback never triggers | `TIINGO_API_KEY` is empty or invalid in `.env`. | Check the key value. The MCP server subprocess loads `.env` itself; verify with `python -c "import os; from dotenv import load_dotenv; load_dotenv(); print(os.getenv('TIINGO_API_KEY')[:8])"` from the project root. |
| Image generation fails | `IMAGE_MODEL`/`TOKENHUB_API_KEY` not set, model not activated (HTTP 402), or invalid key (HTTP 401). | Set them in `.env`, activate the Seedream model in the TokenHub console (Online Inference), and check the key at https://console.tencentcloud.com/tokenhub/apikey. |
| SubAgent delegation not happening | The prompt does not match any SubAgent's description. | Rephrase the prompt to match the target SubAgent's use case (e.g., "write a report", "generate an image"). |

### 7.3 Reset conversation history

Each named conversation stores history in the `memories/` directory. To start
fresh, delete the history file for the conversation name:

```bash
# Example: reset the "research" conversation
rm -f memories/conversation_history_research.md

# Or reset all conversation histories
rm -f memories/conversation_history_*.md
```

---

## Appendix: File location reference

| Component | Path |
| --- | --- |
| Entry point | `main.py` |
| Agent setup | `src/Financial_Agent/core/agent.py` |
| Native tools | `src/Financial_Agent/tools/tools.py` |
| Tool registry | `src/Financial_Agent/tools/registry.py` |
| MCP configuration | `src/Financial_Agent/mcp_servers/mcp.py` |
| MCP manager | `src/Financial_Agent/mcp_servers/manager.py` |
| Yahoo Finance server | `src/Financial_Agent/mcp_servers/servers/yahoo_finance_server.py` |
| SubAgent definitions | `src/Financial_Agent/subagents/subagents.py` |
| SubAgent registry | `src/Financial_Agent/subagents/registry.py` |
| Skills directory | `skills/` |
| Conversation history | `memories/` |
| Generated workspace | `workspaces/` |
| Environment config | `.env` |
| Conda setup guide | `CONDA_SETUP_GUIDE.md` |
| Project README | `README.md` |
