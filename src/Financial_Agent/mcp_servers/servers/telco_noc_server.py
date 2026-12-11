"""Telco NOC MCP server - simulated OSS/NMS for the STEVIA extension.

In a real operator the agent would reach the fault-management (alarms),
inventory (sites, topology) and performance-management (KPIs) systems
through an integration layer. This local MCP server plays that role over the
synthetic Jakarta + North Sumatra dataset in ``data/telco`` so the agent sees the same kind of
interface it would get in production.

Tools are read-only. State-changing actions (dispatch, remote reset) are
native agent tools that require human approval.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Make the project package importable when this file is launched directly.
_SRC = Path(__file__).resolve().parents[3]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from Financial_Agent.telco import data, engine  # noqa: E402

mcp = FastMCP("Telco NOC Data Server")


def _j(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False)


@mcp.tool()
def list_active_incidents() -> str:
    """List network incidents with their detection time, region, alarm count and simulation clock."""
    out = []
    for inc_id in data.list_incident_ids():
        inc = data.load_incident(inc_id)
        st = data.get_state(inc_id)
        alarms = data.active_alarms(inc, st)
        out.append({
            "incident_id": inc_id,
            "title": inc["title"],
            "region": inc["region"],
            "region_code": inc.get("region_code", "JKT"),
            "detected_at": inc["detected_at"],
            "clock_now": data.clock_str(inc, st["clock_min"] / 60.0),
            "active_alarms": len(alarms),
            "restored_sites": len(st.get("restored_sites", {})),
            "available_teams": inc["available_teams"],
        })
    return _j(out)


@mcp.tool()
def get_incident_alarms(incident_id: str) -> str:
    """Return the active alarms of an incident (fault type, site, raise time, battery left) plus blocked-access notes.

    Args:
        incident_id: Incident id, for example INC-JKT-001.
    """
    inc = data.load_incident(incident_id)
    st = data.get_state(incident_id)
    catalog = data.load_fault_catalog()
    sites = data.load_sites()
    now_h = st["clock_min"] / 60.0
    rows = []
    for a in data.active_alarms(inc, st):
        f = catalog[a["fault"]]
        s = sites[a["site_id"]]
        row = {
            "alarm_id": a["alarm_id"], "site_id": a["site_id"], "site_name": s["name"],
            "fault": a["fault"], "label": f["label"], "domain": f["domain"],
            "raised_at": data.clock_str(inc, a.get("raised_min", 0) / 60.0),
            "hub_id": s.get("hub_id"), "is_hub": s.get("is_hub"),
        }
        if a.get("battery_remaining_h") is not None:
            left = a.get("raised_min", 0) / 60.0 + a["battery_remaining_h"] - now_h
            row["battery_left_h"] = round(max(left, 0.0), 2)
        if a.get("note"):
            row["note"] = a["note"]
        rows.append(row)
    return _j({
        "incident_id": incident_id, "title": inc["title"], "description": inc["description"],
        "clock_now": data.clock_str(inc, now_h), "alarms": rows,
        "blocked_sites": inc.get("blocked_sites", []),
        "available_teams": inc["available_teams"],
    })


@mcp.tool()
def get_site_info(site_ids: str) -> str:
    """Return inventory and business attributes for one or more sites.

    Args:
        site_ids: Comma-separated site ids, for example "JKT-KNG-001,JKT-SLM-001".
    """
    sites = data.load_sites()
    out = []
    for sid in [x.strip() for x in site_ids.split(",") if x.strip()]:
        s = sites.get(sid)
        out.append(s if s else {"site_id": sid, "error": "unknown site"})
    return _j(out)


@mcp.tool()
def get_site_kpis(incident_id: str, site_id: str) -> str:
    """Return the site's traffic and business exposure at the incident's current clock time.

    Args:
        incident_id: Incident id (sets the time of day).
        site_id: Site id.
    """
    inc = data.load_incident(incident_id)
    st = data.get_state(incident_id)
    s = data.get_site(site_id)
    now_h = st["clock_min"] / 60.0
    r = engine.site_rates(s, data.clock_hour(inc, now_h))
    return _j({
        "site_id": site_id, "clock_now": data.clock_str(inc, now_h), "profile": s["profile"],
        "traffic_gb_this_hour": round(r["traffic_gb_h"], 1),
        "subscribers_affected_if_down": round(r["subscribers"]),
        "revenue_at_risk_idr_h": round(r["revenue"]),
        "churn_exposure_idr_h": round(r["churn"]),
        "sla_exposure_idr_h": round(r["sla"]),
        "neighbor_coverage": s["neighbor_coverage"], "outages_30d": s["outages_30d"],
    })


@mcp.tool()
def get_hub_topology(site_id: str) -> str:
    """Return transmission topology for a site: its hub (parent) and downstream sites.

    Args:
        site_id: Site id.
    """
    s = data.get_site(site_id)
    sites = data.load_sites()
    hub = sites.get(s.get("hub_id")) if s.get("hub_id") else None
    return _j({
        "site_id": site_id, "is_hub": s.get("is_hub"),
        "downstream_sites": s.get("downstream", []),
        "parent_hub": hub["site_id"] if hub else None,
    })


@mcp.tool()
def get_site_telemetry(incident_id: str) -> str:
    """Live telemetry for every site impacted by an incident: status (on / on battery / degraded / off / isolated / restored), traffic now vs normal (GB/h) and cells on air.

    Args:
        incident_id: Incident id, e.g. INC-JKT-001.
    """
    from Financial_Agent.telco import monitor

    m = monitor.monitor(incident_id, data.load_latest_plan(incident_id))
    return _j({"incident_id": incident_id, "clock_now": m["clock"], "totals": {k: m["totals"][k] for k in
              ("sites_impacted", "sites_on", "traffic_now_gb_h", "traffic_normal_gb_h")},
               "sites": m["telemetry"], "note": m["note"]})


@mcp.resource("noc://network-summary")
def network_summary() -> str:
    """Summary of the synthetic network (Jakarta and North Sumatra): sites, hubs, critical sites, depots and teams."""
    sites = data.load_sites()
    return _j({
        "sites": len(sites),
        "regions": {code: {"name": r["name"], "sites": sum(1 for x in sites.values() if x.get("region") == code),
                           "avg_speed_kmh": r["avg_speed_kmh"]}
                    for code, r in data.load_assumptions().get("regions", {}).items()},
        "hubs": [s["site_id"] for s in sites.values() if s.get("is_hub")],
        "critical_sites": {s["site_id"]: s["critical"] for s in sites.values() if s.get("critical")},
        "depots": list(data.load_depots().values()),
        "teams": list(data.load_teams().values()),
        "note": "Synthetic data for the STEVIA lab.",
    })


@mcp.prompt()
def instruction_manual() -> str:
    """How to use the Telco NOC data server."""
    return (
        "Telco NOC Data Server (simulated OSS/NMS for Jakarta and North Sumatra). "
        "Use list_active_incidents to find incidents, get_incident_alarms for the alarm list, "
        "get_site_info / get_site_kpis for site attributes and business exposure, and "
        "get_hub_topology for transmission dependencies. All tools are read-only. "
        "For the prioritized fix list always call the native tool prioritize_incident_sites; "
        "never rank sites by hand."
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
