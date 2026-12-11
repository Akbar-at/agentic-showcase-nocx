"""
Yahoo Finance MCP Server.

A local MCP server built on the yfinance library that provides real overseas
stock-market data from Yahoo Finance, with an automatic Tiingo fallback when
Yahoo is rate-limited or unavailable (requires TIINGO_API_KEY in .env).

Exposes tools for stock quotes, price history, company information, financial
statements, and a major-indices market summary. Also exposes a market resource
and an instruction prompt for the agent.
"""

import os
import json
from datetime import datetime, timedelta
from pathlib import Path

import yfinance as yf
from mcp.server.fastmcp import FastMCP

# Load the project .env file so this server subprocess can read TIINGO_API_KEY.
# The server runs as its own process, so it must load the environment itself.
try:
    from dotenv import load_dotenv

    _env_path = Path(__file__).resolve().parents[4] / ".env"
    if _env_path.is_file():
        load_dotenv(_env_path)
    else:
        load_dotenv()
except Exception:
    pass

# Initialize the MCP server.
mcp = FastMCP("Yahoo Finance Data Server")


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _safe_value(value) -> str:
    """Return a human-readable string for a possibly-empty data value."""
    if value is None:
        return "N/A"
    if isinstance(value, (int, float)):
        # Format large numbers with commas for readability.
        return f"{value:,.2f}"
    return str(value)


def _format_number(value) -> str:
    """Format a numeric value with commas and two decimal places."""
    if value is None:
        return "N/A"
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return str(value)


# ---------------------------------------------------------------------------
# Tiingo fallback helpers
#
# When Yahoo Finance rate-limits requests (HTTP 429), the data functions below
# fall back to the Tiingo REST API. This requires TIINGO_API_KEY in .env
# (free key available at https://www.tiingo.com/). If no key is configured or
# Tiingo also fails, the original error message is returned.
# ---------------------------------------------------------------------------

def _get_tiingo_key() -> str:
    """Return the configured Tiingo API key, or an empty string."""
    return os.getenv("TIINGO_API_KEY", "").strip()


def _tiingo_request(path: str, params: dict | None = None):
    """Perform a Tiingo REST GET request.

    Args:
        path: Endpoint path relative to https://api.tiingo.com/,
            e.g. "iex" or "tiingo/daily/aapl/prices".
        params: Optional query parameters.

    Returns:
        Parsed JSON (list or dict), or None on any failure.
    """
    key = _get_tiingo_key()
    if not key:
        return None
    try:
        import requests

        url = f"https://api.tiingo.com/{path.lstrip('/')}"
        response = requests.get(url, params={**(params or {}), "token": key}, timeout=15)
        if response.status_code != 200:
            return None
        return response.json()
    except Exception:
        return None


def _period_to_start_date(period: str) -> str:
    """Convert a yfinance-style period label into a start date (YYYY-MM-DD)."""
    now = datetime.now()
    if period == "ytd":
        return f"{now.year}-01-01"
    days_map = {
        "1d": 1, "5d": 5, "1mo": 30, "3mo": 90, "6mo": 180,
        "1y": 365, "2y": 730, "5y": 1825, "10y": 3650, "max": 7300,
    }
    days = days_map.get(period, 30)
    return (now - timedelta(days=days)).strftime("%Y-%m-%d")


def _tiingo_quote(symbol: str) -> str | None:
    """Build a formatted stock quote from Tiingo.

    Tries the IEX real-time endpoint first, then the latest end-of-day close.
    Returns None when Tiingo has no usable data.
    """
    symbol = symbol.upper()

    # Attempt the IEX real-time endpoint first.
    data = _tiingo_request("iex", {"tickers": symbol.lower()})
    if isinstance(data, list) and data:
        quote = data[0]
        last = quote.get("last") or quote.get("lastPrice") or quote.get("tngoLast")
        prev = quote.get("prevClose")
        if last:
            change = ""
            if prev:
                amount = last - prev
                pct = (amount / prev) * 100
                sign = "+" if amount >= 0 else ""
                change = f"Change: {sign}{_format_number(amount)} ({sign}{pct:.2f}%)\n"
            return (
                f"--- Stock Quote [{symbol}] ---\n"
                f"Last price: {_format_number(last)} USD\n"
                f"{change}"
                f"Previous close: {_format_number(prev)} USD\n"
                f"Data source: Tiingo (IEX real-time fallback)"
            )

    # Fall back to the latest end-of-day close.
    start = _period_to_start_date("5d")
    prices = _tiingo_request(f"tiingo/daily/{symbol.lower()}/prices", {"startDate": start})
    if isinstance(prices, list) and prices:
        row = prices[-1]
        close = row.get("close")
        prev = prices[-2].get("close") if len(prices) > 1 else None
        if close:
            change = ""
            if prev:
                amount = close - prev
                pct = (amount / prev) * 100
                sign = "+" if amount >= 0 else ""
                change = f"Change: {sign}{_format_number(amount)} ({sign}{pct:.2f}%)\n"
            date_str = str(row.get("date", ""))[:10]
            return (
                f"--- Stock Quote [{symbol}] ---\n"
                f"Last price (EOD {date_str}): {_format_number(close)} USD\n"
                f"{change}"
                f"Previous close: {_format_number(prev)} USD\n"
                f"Data source: Tiingo (end-of-day fallback)"
            )
    return None


def _tiingo_history(symbol: str, period: str, interval: str) -> str | None:
    """Build a formatted history table from Tiingo daily prices.

    Tiingo's free tier provides end-of-day (daily) data only, so intraday
    intervals return None. Returns None when Tiingo has no usable data.
    """
    if interval != "1d":
        return None
    start = _period_to_start_date(period)
    prices = _tiingo_request(f"tiingo/daily/{symbol.lower()}/prices", {"startDate": start})
    if not isinstance(prices, list) or not prices:
        return None

    # Limit output to the most recent rows to keep the response manageable.
    max_rows = 20
    recent = prices[-max_rows:]
    lines = [f"--- Historical Data [{symbol.upper()}] (last {len(recent)} rows) ---"]
    lines.append(f"Period: {period} | Interval: 1d\n")
    for row in recent:
        date_str = str(row.get("date", ""))[:10]
        lines.append(
            f"{date_str} | "
            f"Open: {_format_number(row.get('open'))} | "
            f"High: {_format_number(row.get('high'))} | "
            f"Low: {_format_number(row.get('low'))} | "
            f"Close: {_format_number(row.get('close'))} | "
            f"Volume: {_format_number(row.get('volume'))}"
        )
    lines.append("\nData source: Tiingo (end-of-day fallback).")
    return "\n".join(lines)


def _tiingo_company_info(symbol: str) -> str | None:
    """Build a formatted company profile from Tiingo metadata.

    Returns None when Tiingo has no metadata for the symbol.
    """
    meta = _tiingo_request(f"tiingo/daily/{symbol.lower()}")
    if not isinstance(meta, dict) or not meta.get("name"):
        return None

    description = meta.get("description") or "N/A"
    if isinstance(description, str) and len(description) > 500:
        description = description[:500] + "..."

    return (
        f"--- Company Profile [{symbol.upper()}] ---\n"
        f"Name: {meta.get('name')}\n"
        f"Exchange: {meta.get('exchange', 'N/A')}\n"
        f"Quote Type: {meta.get('quoteType', 'N/A')}\n"
        f"Data available from: {str(meta.get('startDate', 'N/A'))[:10]}\n"
        f"Website: {meta.get('website', 'N/A')}\n"
        f"Description: {description}\n"
        f"Data source: Tiingo (company metadata fallback)"
    )


def _tiingo_indices_summary() -> str | None:
    """Build the market summary from Tiingo using ETF proxies for the indices.

    Tiingo does not expose raw index symbols (^GSPC etc.), so liquid ETFs
    (SPY, QQQ, DIA) act as proxies. Returns None when no data is available.
    """
    etf_proxies = {
        "spy": "S&P 500 (SPY)",
        "qqq": "Nasdaq 100 (QQQ)",
        "dia": "Dow Jones (DIA)",
    }
    data = _tiingo_request("iex", {"tickers": ",".join(etf_proxies.keys())})
    if not isinstance(data, list) or not data:
        return None

    lines = ["--- Major US Market Indices ---"]
    for quote in data:
        ticker = str(quote.get("ticker", "")).lower()
        name = etf_proxies.get(ticker)
        if not name:
            continue
        last = quote.get("last") or quote.get("tngoLast")
        prev = quote.get("prevClose")
        if last and prev:
            pct = ((last - prev) / prev) * 100
            sign = "+" if pct >= 0 else ""
            lines.append(
                f"{name} ({ticker.upper()}): {_format_number(last)} USD ({sign}{pct:.2f}%)"
            )
        elif last:
            lines.append(f"{name} ({ticker.upper()}): {_format_number(last)} USD")

    if len(lines) == 1:
        return None
    lines.append("\nData source: Tiingo (IEX real-time ETF proxies for the indices).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Resource: Major market indices overview
# ---------------------------------------------------------------------------

@mcp.resource("market://indices")
def get_market_indices() -> str:
    """Return a summary of major US market indices."""
    # Symbols for the S&P 500, Dow Jones, and Nasdaq Composite.
    index_symbols = {
        "^GSPC": "S&P 500",
        "^DJI": "Dow Jones Industrial Average",
        "^IXIC": "Nasdaq Composite",
    }

    lines = ["--- Major US Market Indices ---"]
    failures = 0
    for symbol, name in index_symbols.items():
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.fast_info
            price = getattr(info, "last_price", None)
            prev_close = getattr(info, "previous_close", None)
            if price is None:
                failures += 1
                lines.append(f"{name} ({symbol}): Data unavailable")
                continue
            if prev_close is not None and prev_close != 0:
                change_pct = ((price - prev_close) / prev_close) * 100
                change_sign = "+" if change_pct >= 0 else ""
                lines.append(
                    f"{name} ({symbol}): "
                    f"{_format_number(price)} USD "
                    f"({change_sign}{change_pct:.2f}%)"
                )
            else:
                lines.append(f"{name} ({symbol}): {_format_number(price)} USD")
        except Exception as e:
            failures += 1
            lines.append(f"{name} ({symbol}): Data unavailable ({e})")

    # Every Yahoo request failed (likely rate-limited) — fall back to Tiingo
    # ETF proxies for the indices.
    if failures == len(index_symbols):
        tiingo_text = _tiingo_indices_summary()
        if tiingo_text:
            return tiingo_text

    lines.append("\nData source: Yahoo Finance (via yfinance).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Tool: Get a real-time stock quote
# ---------------------------------------------------------------------------

@mcp.tool()
def get_stock_quote(symbol: str) -> str:
    """
    Retrieve the current stock quote for a given ticker symbol.

    Data source: Yahoo Finance, with an automatic Tiingo fallback when
    Yahoo is rate-limited or unavailable.

    :param symbol: Stock ticker symbol, e.g. "AAPL" for Apple Inc.
    """
    yahoo_error = ""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info

        price = getattr(info, "last_price", None)
        prev_close = getattr(info, "previous_close", None)
        market_cap = getattr(info, "market_cap", None)

        if price is not None:
            change = ""
            if prev_close is not None and prev_close != 0:
                change_amount = price - prev_close
                change_pct = (change_amount / prev_close) * 100
                change_sign = "+" if change_amount >= 0 else ""
                change = f"Change: {change_sign}{_format_number(change_amount)} ({change_sign}{change_pct:.2f}%)\n"

            return (
                f"--- Stock Quote [{symbol}] ---\n"
                f"Last price: {_format_number(price)} USD\n"
                f"{change}"
                f"Previous close: {_format_number(prev_close)} USD\n"
                f"Market cap: {_format_number(market_cap)} USD\n"
                f"Data source: Yahoo Finance (via yfinance)"
            )
    except Exception as e:
        yahoo_error = str(e)

    # Yahoo is rate-limited or unavailable — fall back to Tiingo.
    tiingo_text = _tiingo_quote(symbol)
    if tiingo_text:
        return tiingo_text

    reason = yahoo_error or "no quote data returned by Yahoo Finance"
    return f"Failed to retrieve quote for '{symbol}': {reason}"


# ---------------------------------------------------------------------------
# Tool: Get historical price data
# ---------------------------------------------------------------------------

@mcp.tool()
def get_stock_history(
    symbol: str,
    period: str = "1mo",
    interval: str = "1d",
) -> str:
    """
    Retrieve historical market data for a given ticker symbol.

    Data source: Yahoo Finance, with an automatic Tiingo fallback (daily
    interval only) when Yahoo is rate-limited or unavailable.

    :param symbol: Stock ticker symbol, e.g. "MSFT" for Microsoft.
    :param period: Time period. Valid options: "1d", "5d", "1mo", "3mo",
        "6mo", "1y", "2y", "5y", "10y", "ytd", "max". Defaults to "1mo".
    :param interval: Data interval. Valid options: "1m", "2m", "5m",
        "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo",
        "3mo". Defaults to "1d".
    """
    yahoo_error = ""
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period, interval=interval)

        if not hist.empty:
            # Limit output to the most recent rows to keep the response manageable.
            max_rows = 20
            recent = hist.tail(max_rows)

            lines = [f"--- Historical Data [{symbol}] (last {len(recent)} rows) ---"]
            lines.append(f"Period: {period} | Interval: {interval}\n")

            for date, row in recent.iterrows():
                date_str = date.strftime("%Y-%m-%d %H:%M") if hasattr(date, "strftime") else str(date)
                lines.append(
                    f"{date_str} | "
                    f"Open: {_format_number(row.get('Open'))} | "
                    f"High: {_format_number(row.get('High'))} | "
                    f"Low: {_format_number(row.get('Low'))} | "
                    f"Close: {_format_number(row.get('Close'))} | "
                    f"Volume: {_format_number(row.get('Volume'))}"
                )

            lines.append("\nData source: Yahoo Finance (via yfinance).")
            return "\n".join(lines)
    except Exception as e:
        yahoo_error = str(e)

    # Yahoo is rate-limited or unavailable — fall back to Tiingo (daily only).
    tiingo_text = _tiingo_history(symbol, period, interval)
    if tiingo_text:
        return tiingo_text

    if not yahoo_error and interval != "1d":
        return f"No historical data found for symbol '{symbol}' with period='{period}'."
    reason = yahoo_error or "no data returned by Yahoo Finance"
    return f"Failed to retrieve history for '{symbol}': {reason}"


# ---------------------------------------------------------------------------
# Tool: Get company information
# ---------------------------------------------------------------------------

@mcp.tool()
def get_company_info(symbol: str) -> str:
    """
    Retrieve company profile information for a given ticker symbol.

    Data source: Yahoo Finance, with an automatic Tiingo fallback when
    Yahoo is rate-limited or unavailable.

    :param symbol: Stock ticker symbol, e.g. "GOOGL" for Alphabet Inc.
    """
    yahoo_error = ""
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.info

        if info:
            name = info.get("longName") or info.get("shortName") or symbol
            sector = info.get("sector", "N/A")
            industry = info.get("industry", "N/A")
            market_cap = info.get("marketCap")
            employees = info.get("fullTimeEmployees", "N/A")
            website = info.get("website", "N/A")
            description = info.get("longBusinessSummary", "N/A")

            # Truncate the description to keep the response readable.
            if isinstance(description, str) and len(description) > 500:
                description = description[:500] + "..."

            return (
                f"--- Company Profile [{symbol}] ---\n"
                f"Name: {name}\n"
                f"Sector: {sector}\n"
                f"Industry: {industry}\n"
                f"Market Cap: {_format_number(market_cap)} USD\n"
                f"Full-time Employees: {employees}\n"
                f"Website: {website}\n"
                f"Description: {description}\n"
                f"Data source: Yahoo Finance (via yfinance)"
            )
    except Exception as e:
        yahoo_error = str(e)

    # Yahoo is rate-limited or unavailable — fall back to Tiingo metadata.
    tiingo_text = _tiingo_company_info(symbol)
    if tiingo_text:
        return tiingo_text

    reason = yahoo_error or "no company information returned by Yahoo Finance"
    return f"Failed to retrieve company info for '{symbol}': {reason}"


# ---------------------------------------------------------------------------
# Tool: Get financial statements
# ---------------------------------------------------------------------------

@mcp.tool()
def get_financial_statements(symbol: str, report_type: str = "income") -> str:
    """
    Retrieve financial statements for a given ticker symbol.

    Data source: Yahoo Finance only. Tiingo's free tier does not provide
    fundamentals, so no fallback is applied for this tool.

    :param symbol: Stock ticker symbol, e.g. "AMZN" for Amazon.
    :param report_type: Type of financial statement. Valid options:
        "income" (income statement), "balance" (balance sheet),
        "cashflow" (cash flow statement). Defaults to "income".
    """
    try:
        ticker = yf.Ticker(symbol)

        report_map = {
            "income": ("Income Statement", ticker.financials),
            "balance": ("Balance Sheet", ticker.balance_sheet),
            "cashflow": ("Cash Flow Statement", ticker.cashflow),
        }

        if report_type not in report_map:
            valid_types = ", ".join(report_map.keys())
            return f"Invalid report_type '{report_type}'. Valid options: {valid_types}."

        title, data = report_map[report_type]

        if data is None or data.empty:
            return f"No {title.lower()} data found for symbol '{symbol}'."

        # Format the statement as a readable text table.
        lines = [f"--- {title} [{symbol}] ---"]
        columns = list(data.columns)
        # Limit to the most recent reporting periods.
        max_cols = 4
        for col in columns[:max_cols]:
            col_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
            lines.append(f"\nReporting period: {col_label}")
            for index, value in data[col].items():
                if value is not None and str(value) != "nan":
                    lines.append(f"  {index}: {_format_number(value)}")

        lines.append("\nData source: Yahoo Finance (via yfinance).")
        return "\n".join(lines)
    except Exception as e:
        return f"Failed to retrieve financial statements for '{symbol}': {e}"


# ---------------------------------------------------------------------------
# Tool: Get a summary of major US market indices
# ---------------------------------------------------------------------------

@mcp.tool()
def get_market_summary() -> str:
    """
    Return a summary of major US market indices (S&P 500, Dow Jones, Nasdaq).

    This tool provides a quick overview of the broad US stock market.
    """
    # Reuse the resource logic for consistency.
    return get_market_indices()


# ---------------------------------------------------------------------------
# Prompt: Instruction manual for the Yahoo Finance server
# ---------------------------------------------------------------------------

@mcp.prompt()
def instruction_manual() -> str:
    """
    Explain the Yahoo Finance MCP server and its operating procedure.
    """
    return (
        "You are a financial data assistant. Use the Yahoo Finance MCP server "
        "to retrieve real overseas stock-market data.\n\n"

        "## Available capabilities\n"
        "1. Use `get_stock_quote` to get the current price and change for a ticker symbol.\n"
        "2. Use `get_stock_history` to retrieve historical OHLCV data over a time period.\n"
        "3. Use `get_company_info` to look up a company's sector, industry, and profile.\n"
        "4. Use `get_financial_statements` to retrieve income, balance-sheet, or cash-flow data.\n"
        "5. Use `get_market_summary` or read `market://indices` for major US index levels.\n\n"

        "## Usage guidelines\n"
        "- Ticker symbols follow Yahoo Finance conventions. US stocks use uppercase "
        "symbols such as AAPL, MSFT, GOOGL. Indices use the ^ prefix, e.g. ^GSPC for S&P 500.\n"
        "- All prices are in USD unless stated otherwise.\n"
        "- Primary data comes from Yahoo Finance via the yfinance library. When Yahoo "
        "rate-limits requests, quotes, history, company info, and the market summary "
        "automatically fall back to Tiingo (requires TIINGO_API_KEY in .env).\n"
        "- Financial statements are available from Yahoo Finance only.\n"
        "- Data may be delayed. This is reference data, not investment advice.\n\n"

        "## Procedure\n"
        "1. Identify the ticker symbol from the user's request.\n"
        "2. Select the most relevant tool for the question.\n"
        "3. Present the data clearly with units and context.\n"
        "4. State that the data comes from Yahoo Finance and may be delayed."
    )


if __name__ == "__main__":
    mcp.run()
