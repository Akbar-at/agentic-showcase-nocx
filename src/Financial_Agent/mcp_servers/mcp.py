"""Configuration for the MCP servers available to the Agent."""

import os
from pathlib import Path

# Keep MCP server configuration simple and explicit.
MCP_SERVERS_CONFIG = {
    # Yahoo Finance data server providing real overseas stock-market data.
    # Built locally with yfinance; no API key required.
    "yahoo_finance": {
        "command": os.sys.executable,
        "args": [str(Path(__file__).parent / "servers" / "yahoo_finance_server.py")],
        "transport": "stdio",
    },
    # STEVIA extension: simulated OSS/NMS (alarms, site inventory, KPIs,
    # transmission topology) over the synthetic Jakarta dataset.
    # Tools are exposed as "telco_noc_<tool>".
    "telco_noc": {
        "command": os.sys.executable,
        "args": [str(Path(__file__).parent / "servers" / "telco_noc_server.py")],
        "transport": "stdio",
    },
    # STEVIA extension: live field context - Open-Meteo weather forecast and
    # latest-news grounding (Google News, Tavily fallback).
    # Tools are exposed as "field_context_<tool>".
    "field_context": {
        "command": os.sys.executable,
        "args": [str(Path(__file__).parent / "servers" / "field_context_server.py")],
        "transport": "stdio",
    },
}
