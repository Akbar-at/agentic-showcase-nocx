---
name: field-dispatch-brief
description: Turn the prioritized plan into per-team field work orders (route, stops, fault, SOP steps, safety notes, ETAs) and dispatch them after approval. Use when the user asks to dispatch teams, send work orders, brief the field teams, or "what should Team Alpha do".
---

# Field Dispatch Brief

## Steps

1. Make sure a current plan exists: call `get_incident_status`; if the plan is missing or the
   clock moved, run `prioritize_incident_sites` first.
2. For each fault type in the plan, call `search_noc_knowledge` with the SOP id or fault name to
   get the on-site steps and safety rules.
3. Write one work order per team to `/workspace/telco/dispatch/<INCIDENT_ID>_<TEAM_ID>.md`:

```markdown
# Work order - <Team name> - <INCIDENT_ID>
Depot: <depot> | Capabilities: <...> | Plan: <plan id>

| Seq | Site | Fault | Priority | ETA arrive | ETA restore | Travel km |
|---|---|---|---|---|---|---|

## Stop 1 - <site id> <site name>
- Why first: <reasons from the plan>
- Do: <3-5 steps from the SOP, cite the SOP id>
- Bring: <genset / splicer / spare RRU ...>
- Safety: <rules from GUIDE-FLD-004 if relevant>
(repeat per stop)

Call the NOC when each stop is restored so the plan can be updated.
```

4. Ask for approval and call `dispatch_field_teams(incident_id)`. Report exactly what the tool
   returned.
5. Remind the user that when a team reports a fix, `mark_site_restored` + a re-plan keeps the
   other teams on the best route.
