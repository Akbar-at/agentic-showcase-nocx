# SOP-RAN-004 RRU Hardware Fault and High VSWR

Document type: Standard Operating Procedure | Domain: RAN | Version 4.0 (synthetic)

## Scope
Applies to RRU_FAULT (one radio unit failed, one sector off air) and VSWR_DEGRADED (feeder or connector problem, degraded capacity).

## Impact
- A single RRU failure normally takes down one of three sectors. Neighbouring sectors and sites absorb part of the traffic, so the impact is partial (about one third of the site).
- High VSWR reduces output power and capacity. It is often caused by water ingress in connectors after rain.

## Procedure
1. Try a remote RRU reset once from the NOC. If the alarm persists, dispatch.
2. Dispatch a RAN-capable team with a spare RRU of the correct band.
3. Replace the RRU or re-terminate the connector, run a VSWR sweep, unlock the cell.

## Estimated times
- RRU replacement: about 1.5 hours on site.
- VSWR repair (connector re-termination): about 1.25 hours on site.

## Priority note
A partial outage at a critical site (hospital, airport, government) is still handled with critical priority, because emergency calls and critical services depend on full coverage.
