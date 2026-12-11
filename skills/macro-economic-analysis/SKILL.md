---
name: macro-economic-analysis
description: Query and interpret macroeconomic indicators for a country, a cross-country comparison, or a time-series analysis using web search. Use when a user asks to compare national indicators or understand a country's development trends.
---

# Macroeconomic and Development Analysis

Use this skill to retrieve and explain country-level indicators. Report the observation year, unit, and source. This skill provides data analysis and does not provide investment advice.

## Ground rules

- Do not invent or estimate figures. Query the available data tools.
- Prefer the latest available observation, while identifying its year.
- State the indicator's unit and cite the source.
- Explain gaps, missing years, and any limits in comparability.
- Do not present economic data as an investment recommendation.

## Workflow

### 1. Define the request

Determine whether the user wants a single-country profile, a comparison across countries, or a time-series trend. Select only the indicators needed to answer the question. Use `write_todos` for multi-step work and verify each retrieval before proceeding.

### 2. Retrieve data using web search

Use the `web_search` tool (Tavily) to find macroeconomic data from authoritative sources such as the World Bank, IMF, and national statistics offices.

Common ISO-style country codes: China `CN`, United States `US`, Japan `JP`, Germany `DE`, United Kingdom `GB`, France `FR`, India `IN`, Brazil `BR`, Russia `RU`, Australia `AU`.

Example search queries:

```python
# GDP and growth
web_search(query="United States GDP growth rate 2024 World Bank", count=5)
web_search(query="China GDP current US dollars 2024", count=5)

# Inflation
web_search(query="Japan inflation rate annual percent 2024", count=5)

# Population and social indicators
web_search(query="India total population 2024 World Bank", count=5)
web_search(query="Brazil life expectancy at birth 2024", count=5)
```

### 3. Common indicator definitions

#### Economic indicators

| Indicator | Description | Typical unit |
|----------|-------------|------|
| GDP | Gross domestic product | Current US dollars |
| GDP growth | GDP growth rate | Annual percent |
| GDP per capita | GDP per capita | Current US dollars |
| GNI | Gross national income | Current US dollars |
| Inflation | Consumer price inflation | Annual percent |
| Unemployment | Unemployment rate | Percent of labor force |

#### Social indicators

| Indicator | Description | Typical unit |
|----------|-------------|------|
| Population | Total population | People |
| Life expectancy | Life expectancy at birth | Years |
| Internet users | Internet penetration | Percent of population |

### 4. Analyze and format the results

Organize the findings in a table. Identify trends and meaningful differences, and compare countries only when definitions, units, and observation years are comparable. Label any calculations and state which sources were used.

Suggested report structure:

```markdown
## Macroeconomic Analysis: [Country or Region]

### Scope and Sources
- Period: [year range]
- Source: [web sources used]
- Retrieval date: [date]

### Indicator Results
| Indicator | Latest value | Year | Unit | Source |
|-----------|--------------|------|------|--------|
| GDP | [value] | [year] | Current US dollars | [source] |
| GDP growth | [value] | [year] | Annual percent | [source] |

### Trend and Comparison
[Explain the observed changes and comparable country differences.]

### Key Findings
1. [Finding supported by observations]
2. [Finding supported by observations]
3. [Caveat or data gap]

**Source:** World Bank Open Data, https://data.worldbank.org/
```

Do not convert GDP to trillions or change units without stating the conversion. Avoid rankings unless the retrieved data covers the comparison set and period required to calculate them.

### 5. Save and return the report

When the user requests a file, save the completed Markdown report under the available `workspaces/` directory using the file-writing tool, then use `ls` to verify it exists. Retry the save once if it fails. Tell the user the result and the saved path.

## Example requests

### Compare China and the United States

For a request to compare 2020–2024 GDP, GDP growth, and inflation, use web search to retrieve each indicator for both countries from authoritative sources. Build a comparison table from the search results.

### Review India's development indicators

For a request about population, GDP, education spending, and health, use web search to retrieve the relevant data. Report the year for each observation because data availability may differ across indicators.
