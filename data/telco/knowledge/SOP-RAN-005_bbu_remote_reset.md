# SOP-RAN-005 BBU Software Hang - Remote Reset First

Document type: Standard Operating Procedure | Domain: RAN | Version 2.1 (synthetic)

## Scope
Applies to BBU_HANG (baseband unit not responding, cells off air, hardware alarms absent).

## Remote-first rule
- Always attempt a remote reset from the NOC before dispatching a field team. Around 80 percent of BBU hangs clear with a remote reset, which takes about 15 minutes and costs no truck roll.
- A remote reset is a state-changing action on the live network and requires approval from the NOC shift lead.

## Procedure
1. Confirm the BBU is unreachable over the management channel but transmission is up.
2. Request approval and execute a remote cold reset.
3. Wait 10 minutes for the cells to come back and check the KPIs.
4. If the reset fails, dispatch a RAN-capable team (on-site recovery about 1 hour).
