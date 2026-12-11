---
name: get-gold-price
description: Retrieve current gold prices using the Yahoo Finance MCP server. Use when a user asks for the latest gold price or a quote for gold futures or gold-related instruments.
---

# Get Gold Prices

Use this workflow when the user asks for current gold prices.

## Data integrity requirements

- Never invent or estimate a price.
- Identify the data source and retrieval time.
- Use the Yahoo Finance MCP server to retrieve gold price data.
- Extract and format the relevant figures instead of returning raw data.
- State the currency, unit, source, and retrieval time whenever available.

## Workflow

### 1. Retrieve the gold price from Yahoo Finance

Use the `yahoo_finance_get_stock_quote` tool (tool `get_stock_quote` on server `yahoo_finance`) with the appropriate gold ticker symbol.

Common gold-related Yahoo Finance symbols:

| Symbol | Instrument |
|--------|-----------|
| `GC=F` | Gold futures (COMEX), priced in USD per troy ounce |
| `SI=F` | Silver futures (COMEX), priced in USD per troy ounce |
| `GLD` | SPDR Gold Shares ETF, priced in USD |
| `XAUUSD=X` | Gold spot price, USD per troy ounce |

Example tool call:

```python
yahoo_finance_get_stock_quote(symbol="GC=F")
```

The tool returns the last price, previous close, change, and market cap when available. Treat the returned price as indicative market data, not a guaranteed execution price.

### 2. Handle errors

If the Yahoo Finance MCP tool returns an error or no data, inform the user that the data source is temporarily unavailable. Use the `web_search` tool (Tavily) to search for "current gold price" as a fallback, and cite the web source.

### 3. Format the result

State the source, retrieval time, and unit clearly.

```markdown
## Gold Price

| Instrument | Price | Unit | Change |
|-----------|-------|------|--------|
| Gold futures (GC=F) | XXX.XX | USD/oz | +X.XX% |

**Source:** Yahoo Finance (via yfinance)
**Retrieved:** [date and time]
```

### 4. Add brief context

Summarize the reported price movement when the data provides enough information. Do not make an investment recommendation from a price lookup. Remind the user that the data may be delayed.

## Example decision flow

```text
User asks for a gold quote
    -> Call yahoo_finance_get_stock_quote(symbol="GC=F")
    -> Data available?
        -> Yes: report the price with source and retrieval time
        -> No: use web_search (Tavily) as a fallback
            -> report the web-sourced price with its source
```

## MCP tool details

- Server: `yahoo_finance`
- Tool: `get_stock_quote` (exposed by this application as `yahoo_finance_get_stock_quote`)
- Purpose: Return real-time stock and commodity quote data from Yahoo Finance.
- Output: A formatted text result containing price, change, previous close, and market cap.
