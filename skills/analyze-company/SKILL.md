---
name: analyze-company
description: Analyze a company's profile, financial position, and market performance. Use for requests such as "analyze [company]", "tell me about [company]", or "how is [company] doing?".
---

# Company Analysis

Follow this workflow when a user asks for a company analysis.

## 1. Plan the analysis

Use `write_todos` to track the work:

1. Collect the company profile with `get_company_profile`.
2. Retrieve financial data with `database_search`.
3. Organize the source material.
4. Ask `writer-agent` to draft the report.
5. Review the report and request revisions when needed.
6. Save the final report.

## 2. Collect information

Use `get_company_profile` to find the company's legal name, founding date, founder or CEO, headquarters, employee scale, core business, and stated vision.

Use `database_search` to retrieve available financial metrics, including total revenue, net profit, operating expenses, research and development spending, and cash reserves. Use `web_search` for recent market news when available. Record the source and date for every material claim.

## 3. Draft with `writer-agent`

Call the `task` tool with `agent_id="writer-agent"` and a concise description such as `Draft a company analysis report`. Pass the collected evidence in a structured form:

```json
{
  "company_name": "Company name",
  "profile": "Company profile and source notes",
  "financials": "Financial data with periods and units",
  "market_news": "Recent market developments with source dates"
}
```

Ask for a report with a company overview, financial analysis, market performance, risks and opportunities, and a conclusion. Present financial data in tables, keep the analysis objective, and cite sources.

## 4. Review and revise

Check the draft for completeness, accurate presentation of financial data, readability, and analytical depth. If material sections are missing or unclear, update the task list, give `writer-agent` specific revision requests, and review the revised draft. Do not present unsupported claims as facts.

## 5. Save the report

Save the report as Markdown under `/workspace/company_analysis/`, using a descriptive filename such as `company-name_analysis_YYYY-MM-DD.md`.

Use this structure:

```markdown
# Company Analysis: [Company Name]

> Report date: YYYY-MM-DD

## 1. Company Overview
[Company profile]

## 2. Financial Analysis
[Metrics table and analysis]

## 3. Market Performance
[Recent developments and competitive position]

## 4. Risks and Opportunities
[Evidence-based assessment]

## 5. Conclusion
[Summary]

---

*Generated with DeepAgents. Sources: [list sources used].*
```

## Example request

For a request such as "Analyze Deep Space Intelligence":

1. Plan the six work items above.
2. Call `get_company_profile(company_name="Deep Space Intelligence")` and search available financial and market sources.
3. Send the verified findings to `writer-agent`.
4. Review the draft and request targeted revisions if necessary.
5. Save the report under `/workspace/company_analysis/`.
6. Mark completed items in `write_todos` and tell the user where the file was saved.
