---
name: incident-bottom-line-report
description: Write a management report on an incident's business impact - revenue protected, churn prevented, SLA exposure, critical-service outage and response time - comparing the STEVIA plan with naive dispatch strategies. Use when the user asks for the business case, bottom line, management summary, revenue protected, or an executive report.
---

# Incident Bottom-Line Report

## Steps

1. `compare_dispatch_strategies(incident_id)` - the core evidence.
2. `prioritize_incident_sites(incident_id)` if you need the current plan details (top P1 sites).
3. `search_noc_knowledge("churn repeat outages")` and `search_noc_knowledge("enterprise SLA penalty")`
   for the assumptions to cite (GUIDE-CHURN-003, POL-SLA-002).
4. Optionally delegate the prose to `writer-agent` with the collected numbers.
5. Save to `/workspace/telco/briefs/<INCIDENT_ID>_bottom_line.md`.

## Report structure

```markdown
# Bottom line - <INCIDENT_ID>: <title>

## Headline
One sentence: "The STEVIA plan protects IDR X (Y%) versus traffic-only ranking and restores
critical sites Z hours sooner."

## Results by strategy
(table from compare_dispatch_strategies)

## What drove the difference
- Root-cause first (hub restores N sites in one fix)
- Gensets before battery depletion (outages avoided)
- Critical sites protected
- Distance-aware routes (km driven)

## Revenue protection / Churn prevention / Faster response
(one short paragraph each with numbers)

## Assumptions
Synthetic data; revenue per GB, ARPU, churn and SLA assumptions with doc ids.
```

Keep numbers exactly as returned by the tools (IDR, millions). Do not inflate results.
