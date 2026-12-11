---
name: gold-trading
description: Combine macroeconomic context and gold-price data to produce an educational gold-market analysis and maintain a trading journal. Use when a user asks for gold investment analysis, a current quote, or a trading decision.
---

# Gold Market Analysis and Trading Journal

This skill combines Yahoo Finance gold-price data, web-search macroeconomic context, and a trading journal. Treat conclusions as educational analysis, not personalized investment advice.

## Workflow

### 1. Retrieve the gold price

Use the `yahoo_finance_get_stock_quote` tool on the `yahoo_finance` MCP server with the gold futures symbol `GC=F`. Report the price in USD per troy ounce and include the source and retrieval time.

If the Yahoo Finance tool is unavailable, use the `web_search` tool (Tavily) to search for "current gold price" and cite the web source.

Follow [the gold-price workflow](../get-gold-price/SKILL.md) for details.

### 2. Retrieve macroeconomic context

Use the `web_search` tool (Tavily) to gather recent macroeconomic context. Common search topics include:

- U.S. inflation and interest-rate trends
- GDP growth for major economies
- U.S. dollar index (DXY) movements
- Geopolitical events affecting gold

Example search queries:

```text
web_search(query="U.S. inflation rate latest", count=5)
web_search(query="Federal Reserve interest rate decision", count=5)
web_search(query="U.S. dollar index DXY current", count=5)
```

Consider inflation, growth, interest-rate expectations, currency movements, and geopolitical uncertainty. A factor's relationship with gold is contextual and should not be presented as a guaranteed price signal.

### 3. Assess the evidence

Summarize the evidence for each relevant factor and identify missing or stale data. The following are illustrative heuristics from this example skill, not validated trading rules:

- Potentially supportive factors include rising inflation, slowing growth, a weaker U.S. dollar, or increased geopolitical uncertainty.
- Potentially negative factors include falling inflation, strong growth, a stronger U.S. dollar, or rising real interest rates.
- If the evidence is mixed or incomplete, describe the outlook as uncertain rather than forcing a buy or sell conclusion.

Do not present the analysis as personalized financial advice.

### 4. Save the analysis

Save a Markdown report under `workspaces/`, for example `gold_trading_analysis_YYYYMMDD.md`. Include the data sources, time period, retrieval time, analysis, and limitations.

```markdown
# Gold Market Analysis — [Date]

## Market Snapshot

| Instrument | Price | Unit | Change |
|-----------|-------|------|--------|
| Gold futures (GC=F) | XXX.XX | USD/oz | +X.XX% |

**Gold-price source:** Yahoo Finance (via yfinance)
**Retrieved:** [date and time]

## Macroeconomic Context

| Factor | Latest observation | Source |
|--------|-------------------|--------|
| U.S. inflation | [value] | [web source] |
| Fed interest rate | [value] | [web source] |

## Analysis
[Evidence-based summary, including uncertainties]

## Data Limitations
[Note any delayed data, missing observations, and other relevant limits]
```

If maintaining the cumulative journal, read `workspaces/gold_trading_records.md` first, add the new entry in reverse chronological order, and preserve the earlier records.

## Example requests

For "Analyze whether current conditions support gold prices," retrieve a current quote from Yahoo Finance, gather recent macroeconomic context via web search, assess both supportive and negative factors, and save the analysis.

## MCP and tool reference

- `yahoo_finance.get_stock_quote` returns real-time gold futures quotes (use symbol `GC=F`).
- The application may expose the tool as `yahoo_finance_get_stock_quote`.
- The `web_search` tool (Tavily) provides macroeconomic context from the web.
- The `web_search` tool (Tavily) can also retrieve specific macroeconomic information from the web.
