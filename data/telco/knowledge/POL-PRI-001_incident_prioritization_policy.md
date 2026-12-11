# POL-PRI-001 Multi-Site Incident Prioritization Policy

Document type: Policy | Owner: Head of Network Operations | Version 1.0 (synthetic)

## Purpose
When several sites fail at the same time there are more faults than field teams. This policy defines how the NOC orders the repairs so the business impact is minimised: faster response, revenue protection and churn prevention.

## Principles
1. Critical sites first. Hospitals, airports and government or emergency-service districts are never left waiting behind commercial sites. Regulatory obligations apply.
2. Business impact, not traffic alone. Rank by the combined impact per outage hour: revenue at risk (traffic at that time of day, minus what neighbours absorb), churn exposure (affected subscribers, higher for repeat-failure sites) and enterprise SLA penalties.
3. Fix the root cause. A transmission hub fault is fixed before its isolated downstream sites; one fix restores all of them.
4. Prevent outages that have not happened yet. Mains-failure sites close to battery depletion get a genset before they go down.
5. Distance matters. Order each team's route so that impact restored per hour of travel and repair is maximised. Do not send one team zig-zagging across the city after the highest-traffic sites.
6. Remote first. Faults that can be fixed remotely (BBU hang) are reset from the NOC before any truck roll.
7. Safety over speed. Sites whose access is unsafe (flooding, riots, fire) are not dispatched until the field supervisor clears access.

## Priority scale
- P1: act now. Critical sites that are down or have less than 1 hour of battery, the largest business impact, remote resets and work already in progress.
- P2: next wave, high impact.
- P3: planned in the current shift.
- P4: low impact, fixed after higher priorities.

## Re-planning
Re-plan whenever a new alarm arrives, a site is restored or a team becomes unavailable. Teams already on site finish their current job before being re-routed.
