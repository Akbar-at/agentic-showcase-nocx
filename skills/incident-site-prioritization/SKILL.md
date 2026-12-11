---
name: incident-site-prioritization
description: Produce the prioritized site fix list for a multi-site network incident - which sites to fix first and which field team goes where - based on business impact (revenue, churn, SLA, critical sites) and distance between sites. Use when the user reports an incident or alarms, asks "which sites first", "prioritize sites", "site fix list", "re-plan", or mentions an INC-* incident id.
---

# Incident Site-Fix Prioritization

Goal: faster response to failure, revenue protection and churn prevention.
You orchestrate and explain. The ranking itself is ALWAYS computed by the deterministic tool
`prioritize_incident_sites`. Never rank sites by hand and never invent numbers.

## Workflow

Track the steps with `write_todos`.

1. **Identify the incident.** If no incident id is given, call `telco_noc_list_active_incidents`
   and pick the one the user means (ask only if it is genuinely ambiguous).
2. **Triage.** Follow the `incident-triage` skill: get the alarms with
   `telco_noc_get_incident_alarms`, identify root causes (hub transmission faults that isolate
   downstream sites), battery-backed sites close to depletion, remote-fixable faults, critical
   sites and blocked access.
3. **Check field conditions.** Call `field_context_get_incident_weather` and
   `field_context_get_incident_news`. Heavy rain or storms: warn that ETAs may slip and access
   roads may flood; news about PLN outages, floods or landslides: mention it as supporting
   evidence for the root cause (cite source and date).
4. **Ground in policy.** Call `search_noc_knowledge` for the policy and the SOPs of the fault
   types present (e.g. "multi-site prioritization policy", "genset before battery depletion",
   "fiber cut hub downstream"). Cite doc ids such as POL-PRI-001 or SOP-PWR-001.
5. **Prioritize.** Call `prioritize_incident_sites(incident_id=...)`. Use default weights unless
   the user asks otherwise (e.g. "protect enterprise customers" -> raise `sla_weight`,
   "focus on churn" -> raise `churn_weight`). The plan is saved for the console map.
6. **Prove the bottom line.** Call `compare_dispatch_strategies(incident_id=...)`.
7. **Act - with approval.** Approval is built into these tools: when you call them, execution
   pauses and the operator sees Approve / Reject. So do NOT ask for permission in chat first -
   call the tool and let the approval step do its job. Only skip a call if the user explicitly
   said not to act (e.g. "do not dispatch yet").
   - For every REMOTE_RESET row, call `remote_reset_site(incident_id, site_id)`.
   - Then call `dispatch_field_teams(incident_id)` to send the plan as work orders.
   - If the operator rejects, accept it, say what remains pending, and continue.
   - Never claim an action happened unless the tool returned success.
8. **Write the brief** to `/workspace/telco/briefs/<INCIDENT_ID>.md` with `write_file`
   (format below). The console shows this file next to the map.
9. **Answer** in chat with a short version of the brief.

## Output format (brief and chat answer)

```markdown
# <INCIDENT_ID> Site Fix Priority - <clock time>
**Situation:** <1-2 sentences: what failed, sites down, subscribers affected, impact IDR/h>
**Root causes:** <hub faults and what they isolate; power; RAN>
**Field conditions:** <weather risk and peak time; relevant news with source and date>

## Fix list
| # | P | Site | Fault | Action / Team | ETA restore | Why |
(top 10 rows from the tool, same order, keep P1-P4 and ETAs exactly as returned)

## Field routes
- Team X: site -> site -> site (km, done by HH:MM)

## Bottom line
- vs traffic-only / FIFO / nearest-first: IDR saved, subscriber-hours saved, critical outage hours
- Revenue protection, churn prevention, faster response in one line each

## Actions
- Remote resets: <done / pending approval>
- Dispatch: <done / pending approval>
- Watch: <battery sites, blocked sites, what triggers a re-plan>

Sources: <doc ids used>
```

## Re-planning

When the user says a new alarm arrived, a site is restored, or a team is unavailable:
call `get_incident_status`, then `prioritize_incident_sites` again (teams already working stay
locked to their current job), explain what changed versus the previous plan (new P1s, re-routed
teams), and ask for approval to re-dispatch.

## Rules

- Critical sites (hospital, airport, government) that are down or have < 1 h battery are P1.
- Never dispatch to a BLOCKED site; say why and when to re-check (GUIDE-FLD-004, and GUIDE-FLD-005 for North Sumatra landslides).
- Incidents belong to a region (Jakarta or North Sumatra); only that region's teams are used. In North Sumatra distances are long, so explain route order in km and hours.
- Do not send teams to sites that are only SITE_ISOLATED - fix the hub (SOP-TX-002).
- All data is synthetic lab data; say so if the user asks about real figures.
