"""Live restoration monitor: site telemetry, MTTR vs baseline and revenue saved.

For every fault task of an incident (including ones already restored):

- Baseline MTTR: this site's average time to restore over the last 3 months
  under today's manual process (synthetic: by fault type and region, +0.4% per
  km from the nearest FME office)
  (``fault_catalog.json`` -> ``baseline_mttr_h``). Counted from outage start
  (for mains failures, from battery depletion).
- STEVIA MTTR: actual (restored) or projected (planned ETA) outage time.
- Revenue per hour: revenue at risk of the task's affected sites at the hour
  the outage starts (hub tasks include their isolated downstream sites).
- Baseline revenue impact = baseline MTTR x revenue/h; STEVIA impact = STEVIA
  MTTR x revenue/h; saving = the difference. Realized saving counts restored
  tasks only; projected saving adds planned ETAs.

Telemetry is a deterministic mock: status (on / on battery / degraded / off /
isolated / restored), live traffic versus normal for the current hour, and
cells on air, derived from the simulated incident state.
"""

from __future__ import annotations

import math
from typing import Any

from Financial_Agent.telco import data, engine


def _nearest_office_km(site: dict, region: str) -> float:
    best = None
    for d in data.load_depots().values():
        if d.get("region", region) != region:
            continue
        km = engine.haversine_km(site["lat"], site["lon"], d["lat"], d["lon"])
        best = km if best is None else min(best, km)
    return best or 0.0


def baseline_mttr_h(task: dict, region: str) -> float:
    cat = data.load_fault_catalog()
    a = data.load_assumptions()
    base = cat[task["fault"]].get("baseline_mttr_h", {}).get(region)
    if base is None:
        base = 5.0
    site = data.get_site(task["site_id"])
    factor = 1.0 + float(a.get("baseline_access_per_km", 0.004)) * _nearest_office_km(site, region)
    return round(base * factor, 2)


def _revenue_rate(incident: dict, task: dict) -> float:
    sites = data.load_sites()
    total = 0.0
    for aff in task["affected"]:
        r = engine.site_rates(sites[aff["site_id"]], data.clock_hour(incident, aff["down_at_h"]), aff["impact"])
        total += r["revenue"]
    return total


def _jitter(site_id: str, clock_min: int) -> float:
    h = sum(ord(c) for c in site_id)
    return 0.93 + 0.14 * (0.5 + 0.5 * math.sin(h * 0.7 + clock_min * 0.21))


def monitor(incident_id: str, plan: dict | None = None) -> dict[str, Any]:
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    region = incident.get("region_code", "JKT")
    now_h = state["clock_min"] / 60.0
    restored = state.get("restored_sites", {})
    sites = data.load_sites()
    plan = plan or engine.plan_incident(incident_id, persist=False)
    plan_rows = {r["task_id"]: r for r in plan["tasks"]}
    blocked_ids = {b["site_id"] for b in incident.get("blocked_sites", [])}

    # Every fault raised so far, including those already restored.
    all_tasks = engine.build_tasks(incident, {**state, "restored_sites": {}})
    dispatch = state.get("dispatch") or {}
    dispatched_ids = {st["task_id"] for stops in dispatch.get("stops", {}).values() for st in stops}

    rows, site_status = [], {}
    for t in all_tasks:
        rate = _revenue_rate(incident, t)
        base = baseline_mttr_h(t, region)
        down = t["down_at_h"]
        row = plan_rows.get(t["task_id"])
        restored_at = restored.get(t["site_id"])
        if restored_at is not None:
            restore_h, kind = restored_at / 60.0, "restored"
        elif row and row.get("restore_h") is not None:
            restore_h = row["restore_h"]
            kind = "in_progress" if row["action"] == "IN_PROGRESS" else "planned"
        else:
            restore_h, kind = None, "blocked" if t["site_id"] in blocked_ids else "unplanned"
        stevia_h = max(0.0, restore_h - down) if restore_h is not None else base
        saving_h = base - stevia_h if restore_h is not None else 0.0
        lost_so_far = rate * max(0.0, min(now_h, restore_h if restore_h is not None else now_h) - down)
        site = sites[t["site_id"]]
        rows.append({
            "task_id": t["task_id"], "site_id": t["site_id"], "site_name": site["name"], "fault": t["fault"],
            "affected_sites": [a["site_id"] for a in t["affected"]], "critical": site.get("critical"),
            "priority": row["priority"] if row else None, "team_name": row.get("team_name") if row else None,
            "state": kind, "dispatched": t["task_id"] in dispatched_ids,
            "down_at": data.clock_str(incident, down), "restore_at": data.clock_str(incident, restore_h) if restore_h is not None else None,
            "baseline_mttr_h": base, "stevia_mttr_h": round(stevia_h, 2),
            "mttr_delta_h": round(saving_h, 2), "faster": saving_h > 0.05, "slower": saving_h < -0.05,
            "projected": kind in ("planned", "in_progress"),
            "revenue_idr_h": round(rate), "baseline_revenue_idr": round(rate * base),
            "stevia_revenue_idr": round(rate * stevia_h), "saving_idr": round(rate * saving_h),
            "revenue_lost_so_far_idr": round(lost_so_far),
            "_down": down, "_restore": restore_h, "_rate": rate, "_base": base,
        })
        for aff in t["affected"]:
            site_status.setdefault(aff["site_id"], []).append((t, aff, kind, restore_h))

    # Telemetry per impacted site.
    cells = int(data.load_assumptions().get("telemetry_cells_per_site", 3))
    telemetry = []
    for sid, entries in site_status.items():
        s = sites[sid]
        normal = engine.site_rates(s, data.clock_hour(incident, now_h))["traffic_gb_h"]
        status, factor, note = "on", 1.0, ""
        for t, aff, kind, restore_h in entries:
            if sid in restored or (restore_h is not None and kind == "restored"):
                continue
            if now_h < aff["down_at_h"]:
                status, note = "battery", f"{aff['down_at_h'] - now_h:.1f} h battery left"
                continue
            if aff["impact"] < 1.0:
                if status not in ("off", "isolated"):
                    status, factor, note = "degraded", 1.0 - aff["impact"], f"{round(aff['impact'] * cells)} of {cells} cells off air"
            elif sid != t["site_id"]:
                status, factor, note = "isolated", 0.0, f"isolated by hub {sites[t['site_id']]['name']}"
            else:
                status, factor, note = "off", 0.0, data.load_fault_catalog()[t["fault"]]["label"]
        if sid in restored:
            status, factor, note = "restored", 1.0, f"restored at {data.clock_str(incident, restored[sid] / 60.0)}"
        team_on_site = any(k == "in_progress" for _, _, k, _ in entries) and status in ("off", "isolated", "degraded")
        live = normal * factor * (_jitter(sid, state["clock_min"]) if factor > 0 else 0.0)
        telemetry.append({
            "site_id": sid, "site_name": s["name"], "status": status, "note": note, "team_on_site": team_on_site,
            "traffic_gb_h": round(live, 1), "normal_gb_h": round(normal, 1),
            "cells_on": cells if status in ("on", "battery", "restored") else (cells - round((1 - factor) * cells) if status == "degraded" else 0),
            "cells": cells, "subscribers": s["subscribers"],
        })
    order = {"off": 0, "isolated": 1, "degraded": 2, "battery": 3, "restored": 4, "on": 5}
    telemetry.sort(key=lambda x: (order[x["status"]], -x["normal_gb_h"]))

    # Revenue curves: cumulative revenue lost, STEVIA (actual + projected) vs baseline MTTR.
    ends = [r["_restore"] for r in rows if r["_restore"] is not None] + [r["_down"] + r["_base"] for r in rows] + [now_h]
    horizon = max(ends) + 0.25
    steps = [round(i / 6, 3) for i in range(int(horizon * 6) + 2)]

    def cum(t, use_baseline):
        tot = 0.0
        for r in rows:
            end = r["_down"] + r["_base"] if use_baseline or r["_restore"] is None else r["_restore"]
            tot += r["_rate"] * max(0.0, min(t, end) - r["_down"])
        return round(tot)

    series = {"hours": steps, "clock": [data.clock_str(incident, t) for t in steps],
              "stevia": [cum(t, False) for t in steps], "baseline": [cum(t, True) for t in steps], "now_h": now_h}

    done = [r for r in rows if r["state"] == "restored"]
    totals = {
        "tasks": len(rows), "restored": len(done),
        "sites_impacted": len(telemetry), "sites_on": sum(1 for x in telemetry if x["status"] in ("on", "battery", "restored")),
        "traffic_now_gb_h": round(sum(x["traffic_gb_h"] for x in telemetry), 1),
        "traffic_normal_gb_h": round(sum(x["normal_gb_h"] for x in telemetry), 1),
        "revenue_at_risk_idr_h": round(sum(r["_rate"] for r in rows if r["state"] != "restored" and now_h >= r["_down"])),
        "revenue_lost_so_far_idr": sum(r["revenue_lost_so_far_idr"] for r in rows),
        "baseline_revenue_idr": sum(r["baseline_revenue_idr"] for r in rows),
        "stevia_revenue_idr": sum(r["stevia_revenue_idr"] for r in rows),
        "saving_projected_idr": sum(r["saving_idr"] for r in rows),
        "saving_realized_idr": sum(r["saving_idr"] for r in done),
        "avg_baseline_mttr_h": round(sum(r["baseline_mttr_h"] for r in rows) / len(rows), 2) if rows else 0,
        "avg_stevia_mttr_h": round(sum(r["stevia_mttr_h"] for r in rows) / len(rows), 2) if rows else 0,
        "faster_count": sum(1 for r in rows if r["faster"]), "slower_count": sum(1 for r in rows if r["slower"]),
        "undispatched": sum(1 for r in rows if r["state"] == "planned" and not r["dispatched"] and dispatch),
    }
    for r in rows:
        for k in ("_down", "_restore", "_rate", "_base"):
            r.pop(k)
    rows.sort(key=lambda r: ({"in_progress": 0, "planned": 1, "blocked": 2, "unplanned": 3, "restored": 4}[r["state"]], r["restore_at"] or "99"))
    return {"incident_id": incident_id, "clock": data.clock_str(incident, now_h), "clock_min": state["clock_min"],
            "dispatched": bool(dispatch), "totals": totals, "tasks": rows, "telemetry": telemetry, "series": series,
            "note": "Mock telemetry derived from the simulated incident; baseline MTTR is the site's 3-month average under today's process (synthetic)."}
