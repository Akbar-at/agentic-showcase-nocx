# REF-3GPP-ALARM Alarm Management Background (summary)

Document type: Reference summary (synthetic paraphrase, not the standard text)

## Alarm concepts
- 3GPP fault management (TS 32.111 series) defines alarms with a perceived severity (critical, major, minor, warning), a probable cause and an event type (communications, equipment, environmental, processing error, quality of service).
- Correlation groups many symptom alarms under one root-cause alarm. Example: a transport failure at a hub produces communication alarms at every dependent site; the root cause is the hub's transmission equipment.

## Mapping used in this lab
- FIBER_CUT and MW_LINK_DOWN: communications alarms, root cause.
- SITE_ISOLATED: communications symptom alarm at downstream sites.
- MAINS_FAILURE and POWER_SITE_DOWN: environmental / power alarms.
- RRU_FAULT and BBU_HANG: equipment and processing-error alarms.
- VSWR_DEGRADED: equipment alarm with quality-of-service impact.
