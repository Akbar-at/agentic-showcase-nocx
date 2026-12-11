# SOP-TX-002 Fiber Cut and Transmission Hub Outage

Document type: Standard Operating Procedure | Domain: Transmission | Version 2.4 (synthetic)

## Scope
Applies to FIBER_CUT (loss of signal on the fiber transport link) and to SITE_ISOLATED symptom alarms that are caused by an upstream hub.

## Root-cause correlation
- A transmission hub (fiber point of presence) carries the backhaul of its downstream microwave sites. When the hub's fiber is cut, every downstream site raises SITE_ISOLATED (S1/backhaul down) within 1 to 2 minutes.
- Do NOT dispatch teams to the isolated downstream sites. They have no local fault. Fixing the hub restores all of them at once.
- One hub fix therefore restores the impact of several sites: hubs must be ranked by the combined impact of the hub and its downstream sites.

## Procedure
1. Confirm the LOS with an OTDR measurement from the NOC side to locate the cut distance.
2. Check for third-party roadworks or excavation reported in the area.
3. Dispatch a transmission-capable team with a fusion splicer and spare cable.
4. Splice, test with OTDR, and confirm the downstream sites clear their SITE_ISOLATED alarms.

## Estimated times
- Fiber splice including travel on site, trenching and testing: about 3 hours.
- Temporary restoration with a microwave bypass link, where available: about 2 hours.
