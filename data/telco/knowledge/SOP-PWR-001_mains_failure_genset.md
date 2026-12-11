# SOP-PWR-001 Mains Failure and Mobile Genset Deployment

Document type: Standard Operating Procedure | Domain: Power | Owner: NOC Jakarta | Version 3.2 (synthetic)

## Scope
Applies to alarms MAINS_FAILURE (site running on battery after a PLN grid cut) and POWER_SITE_DOWN (battery depleted, site off air).

## Key facts
- A site on battery stays on air until the battery is depleted. Typical backup in Jakarta is 2 to 6 hours, but aged battery banks can deliver less than half of the rated time.
- Dispatching a mobile genset BEFORE the battery is depleted prevents the outage completely. This is the cheapest outage to avoid, so mains-failure sites with less than 1 hour of battery left must be treated as urgent.
- If the battery has more than 3 hours left and PLN estimates restoration within 2 hours, the NOC may hold the dispatch and monitor.

## Procedure
1. Check the battery voltage and the remaining-time estimate from the power system (rectifier) KPIs.
2. Ask PLN for the estimated restoration time of the feeder.
3. If remaining battery time < estimated PLN restoration + 30 minutes, dispatch a power-capable team with a mobile genset.
4. On site: connect the genset to the ATS/genset socket, verify rectifier output and battery charging.
5. Stay on site until PLN power is stable for 15 minutes or hand over the genset with a fuel plan.

## Estimated times
- Genset hook-up on site: 45 minutes (MAINS_FAILURE, site still on air).
- Recovery of a site that is already down: 60 minutes (includes rectifier restart and cell unlock).

## Safety
- Never connect a genset in standing water. Follow GUIDE-FLD-004 during floods.
