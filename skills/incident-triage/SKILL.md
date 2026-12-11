---
name: incident-triage
description: Triage the alarms of a network incident - correlate root causes (transmission hub faults isolating downstream sites), spot battery-backed sites close to depletion, remote-fixable faults, critical sites and blocked access - and summarise the situation. Use when the user asks what is happening in an incident, to analyse alarms, or as the first step before site prioritization.
---

# Incident Triage

## Steps

1. `telco_noc_get_incident_alarms(incident_id)` - the active alarm list, blocked sites and
   available teams.
2. For every site that raises `SITE_ISOLATED`, call `telco_noc_get_hub_topology(site_id)` to find
   its parent hub. If the hub has FIBER_CUT / MW_LINK_DOWN / power alarms, the hub is the root cause:
   the isolated sites need no separate dispatch (SOP-TX-002).
3. For hubs and the largest sites, `telco_noc_get_site_kpis(incident_id, site_id)` gives traffic,
   subscribers and IDR exposure at the current time of day.
4. `telco_noc_get_site_info` for critical / VIP / enterprise attributes when needed.
5. Use `search_noc_knowledge` for the SOP of each fault type present.
6. **Field context (live, MCP `field_context`):**
   - `field_context_get_incident_weather(incident_id)` - rain, storms and wind for the impacted
     areas. High risk means slower travel, flooded access and microwave alignment issues
     (GUIDE-FLD-004, SOP-TX-003); say which areas and when the peak is.
   - `field_context_get_incident_news(incident_id)` - latest news (PLN outages, floods,
     landslides, roadworks). Use it to confirm or explain root causes, e.g. a reported PLN
     feeder trip or plant fire explains mains failures. Cite source and date. The lab incident is
     simulated while weather and news are real, so present them as real-world context.

## Classify each alarm

| Class | Alarms | What it means |
|---|---|---|
| Root cause - transmission | FIBER_CUT, MW_LINK_DOWN | Hub faults take downstream sites with them |
| Symptom | SITE_ISOLATED | Do not dispatch; fixed by the hub |
| Power - preventable | MAINS_FAILURE | On battery; a genset before depletion avoids the outage |
| Power - down | POWER_SITE_DOWN | Genset needed now |
| RAN - partial | RRU_FAULT, VSWR_DEGRADED | Partial impact, neighbours help |
| RAN - remote | BBU_HANG | Remote reset first (SOP-RAN-005) |

## Output

A short situation summary: number of alarms vs real root causes, sites down now vs at risk
(with battery time left), subscribers affected, critical sites involved, blocked sites, teams
available, and field conditions (weather risk, relevant news with source and date). Then continue with the `incident-site-prioritization` skill if the user wants a plan.
