# SOP-TX-003 Microwave Link Down

Document type: Standard Operating Procedure | Domain: Transmission | Version 1.9 (synthetic)

## Scope
Applies to MW_LINK_DOWN and to orphan SITE_ISOLATED alarms when no upstream hub fault is found.

## Common causes
- Antenna misalignment after strong wind or heavy rain.
- ODU (outdoor unit) hardware failure.
- Rain fade on high-frequency links (usually clears by itself within 30 minutes).

## Procedure
1. Check the received signal level history. If the link degraded during heavy rain and is recovering, wait 30 minutes before dispatching.
2. If the link is fully down, dispatch a transmission-capable team with a spare ODU and alignment kit.
3. Re-align or replace the ODU, verify RSL within plus or minus 3 dB of the design value.

## Estimated times
- Re-alignment or ODU swap on site: about 1.5 hours.
