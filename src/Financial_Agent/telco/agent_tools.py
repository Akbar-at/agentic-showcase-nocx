"""Native agent tools for the STEVIA telecom extension.

These are imported into ``Financial_Agent/tools/tools.py`` so the baseline's
automatic tool discovery registers them. Read-only tools run freely;
state-changing tools (remote reset, dispatch, restore) are listed in
``tools/registry.py`` so they pause for human approval.
"""

from __future__ import annotations

import json

from langchain.tools import tool

from Financial_Agent.telco import data, engine, operations, rag


def _m(v: float) -> str:
    return f"{v / 1e6:,.1f}M"


def _plan_text(plan: dict, max_rows: int = 25) -> str:
    s = plan["summary"]
    e = s["expected"]
    lines = [
        f"PLAN {plan['plan_id']} | {plan['incident_id']} | {plan['title']}",
        f"Clock {plan['now_clock']} | strategy: {plan['strategy_label']} | teams: {', '.join(plan['teams_used'])}",
        f"Now: {s['sites_down_now']} tasks with sites down, {s['subscribers_affected']:,} subscribers affected "
        f"(HVC {s['segments_down']['HVC']:,} / MVC {s['segments_down']['MVC']:,} / LVC {s['segments_down']['LVC']:,}), "
        f"{s['subscribers_at_risk']:,} more at risk on battery, "
        f"business impact IDR {_m(s['impact_rate_idr_h'])}/h (revenue IDR {_m(s['revenue_rate_idr_h'])}/h).",
        f"Potential impact if nothing is fixed in the next {s['potential_impact_idr']['horizon_h']:g} h: "
        f"IDR {_m(s['potential_impact_idr']['total'])} (revenue {_m(s['potential_impact_idr']['revenue'])}, "
        f"churn {_m(s['potential_impact_idr']['churn'])}, SLA {_m(s['potential_impact_idr']['sla'])}; "
        f"{_m(s['potential_impact_idr']['from_at_risk'])} of it from sites still on battery, "
        f"which add IDR {_m(s['at_risk_rate_idr_h'])}/h once depleted).",
        f"Priority counts: {s['priority_counts']} | remote resets: {s['remote_resets']} | blocked: {s['blocked']}",
        f"Expected with this plan: total impact IDR {_m(e['total_impact_idr'])} "
        f"(revenue {_m(e['revenue_lost_idr'])}, churn {_m(e['churn_exposure_idr'])}, SLA {_m(e['sla_penalty_idr'])}), "
        f"all restored in {e['all_restored_by_h']} h, critical outage {e['critical_outage_h']} h, {e['km_driven']} km driven.",
        "",
        "| # | P | Score | Site | Fault | Action | Team/seq | ETA arrive | ETA restore | Traffic GB/h | Subs (HVC) | Impact/h | Potential | Key reasons |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in plan["tasks"][:max_rows]:
        team = f"{r['team_name']} #{r['sequence']}" if r["action"] == "DISPATCH" else (r["team_name"] or "-")
        reasons = "; ".join(r["reasons"][:3])
        lines.append(
            f"| {r['rank']} | {r['priority']} | {r['priority_score']} | {r['site_id']} {r['site_name']} | "
            f"{r['fault']} | {r['action']} | {team} | {r['eta_arrival'] or '-'} | {r['eta_restore'] or '-'} | "
            f"{r['traffic_gb_h']} | {r['subscribers_affected']:,} ({r['segments']['HVC']:,}) | "
            f"{_m(r['impact_rate_idr_h']['total'])} | {_m(r['potential_impact_idr']['total'])} | {reasons} |"
        )
    lines.append("")
    lines.append("Routes: " + " || ".join(
        f"{v['team_name']}: " + " -> ".join(st["site_id"] for st in v["stops"]) + f" ({v['km']} km, done {v['done_at']})"
        for v in plan["routes"].values() if v["stops"]))
    lines.append("The plan is saved and shown on the STEVIA console map.")
    return "\n".join(lines)


@tool
def prioritize_incident_sites(
    incident_id: str,
    revenue_weight: float = 1.0,
    churn_weight: float = 1.0,
    sla_weight: float = 1.0,
    critical_penalty_idr_h: float = 15000000,
    team_ids: str = "",
) -> str:
    """Build the prioritized site fix list for an incident (deterministic engine).

    Correlates alarms (hub root cause), computes business impact per site
    (revenue at risk, churn exposure, enterprise SLA), assigns field teams by
    capability and orders each route by impact restored per hour of travel and
    repair (distance-aware). Returns the ranked list with P1-P4 priority,
    team, ETA and reasons, and saves it for the console map.

    Args:
        incident_id: Incident id, e.g. INC-JKT-001.
        revenue_weight: Weight for revenue at risk (default 1.0).
        churn_weight: Weight for churn exposure (default 1.0).
        sla_weight: Weight for enterprise SLA exposure (default 1.0).
        critical_penalty_idr_h: Policy penalty per outage hour at critical sites (default 15,000,000).
        team_ids: Optional comma-separated team ids; default = teams available for the incident.
    """
    try:
        teams = [t.strip() for t in team_ids.split(",") if t.strip()] or None
        plan = engine.plan_incident(
            incident_id,
            weights={"revenue": revenue_weight, "churn": churn_weight, "sla": sla_weight,
                     "critical_penalty_idr_h": critical_penalty_idr_h},
            team_ids=teams,
        )
        return _plan_text(plan)
    except Exception as exc:  # noqa: BLE001
        return f"Error building plan: {exc}"


@tool
def compare_dispatch_strategies(incident_id: str) -> str:
    """Simulate the incident with naive dispatch strategies (FIFO, nearest-first, traffic-only) versus the STEVIA plan and report the bottom-line difference (revenue, churn, SLA, subscriber-hours, critical outage, time to restore).

    Args:
        incident_id: Incident id, e.g. INC-JKT-001.
    """
    try:
        c = engine.compare_strategies(incident_id)
    except Exception as exc:  # noqa: BLE001
        return f"Error comparing strategies: {exc}"
    lines = [f"Strategy comparison for {incident_id} at {c['now_clock']} (same teams, travel and repair model):",
             "| Strategy | Total impact | Revenue lost | Churn exposure | SLA | Subscriber-hours | Critical outage h | All restored in h | km |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s, r in c["results"].items():
        lines.append(f"| {r['label']} | {_m(r['total_impact_idr'])} | {_m(r['revenue_lost_idr'])} | "
                     f"{_m(r['churn_exposure_idr'])} | {_m(r['sla_penalty_idr'])} | {r['subscriber_hours']:,} | "
                     f"{r['critical_outage_h']} | {r['all_restored_by_h']} | {r['km_driven']} |")
    lines.append("")
    for s, v in c["savings_vs"].items():
        lines.append(f"vs {engine.STRATEGY_LABELS[s]}: saves IDR {_m(v['impact_saved_idr'])} "
                     f"({v['impact_saved_pct']}%), {v['subscriber_hours_saved']:,} subscriber-hours")
    lines.append(c["note"])
    return "\n".join(lines)


@tool
def search_noc_knowledge(query: str, top_k: int = 4) -> str:
    """Search the NOC knowledge base (SOPs, prioritization policy, SLA, churn and field-safety guides). Cite the returned doc_id in answers.

    Args:
        query: What to look up, e.g. "genset before battery depletion" or "fiber cut hub downstream".
        top_k: Number of passages to return (default 4).
    """
    hits = rag.search(query, top_k=max(1, min(int(top_k), 8)))
    if not hits:
        return "No matching knowledge found. Available documents: " + ", ".join(d["doc_id"] for d in rag.list_documents())
    return "\n\n".join(f"[{h['doc_id']} - {h['section']}] (score {h['score']})\n{h['text']}" for h in hits)


@tool
def get_incident_status(incident_id: str) -> str:
    """Return the operational status of an incident: simulation clock, active alarms, restored sites, remote actions, dispatched plan and recent events.

    Args:
        incident_id: Incident id, e.g. INC-JKT-001.
    """
    try:
        return json.dumps(operations.status(incident_id), indent=1)
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"


@tool
def get_restoration_scorecard(incident_id: str) -> str:
    """Live restoration scorecard: per fault, baseline MTTR (the site's 3-month average under today's manual process) vs STEVIA resolution time (actual or ETA), revenue per hour, and revenue saved; plus revenue lost so far and revenue at risk now.

    Args:
        incident_id: Incident id.
    """
    from Financial_Agent.telco import monitor as _monitor

    try:
        m = _monitor.monitor(incident_id, data.load_latest_plan(incident_id))
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"
    t = m["totals"]
    lines = [
        f"Scorecard {incident_id} at {m['clock']} ({'dispatched' if m['dispatched'] else 'not dispatched yet'}): "
        f"{t['restored']}/{t['tasks']} faults restored, {t['sites_on']}/{t['sites_impacted']} sites on air, "
        f"traffic {t['traffic_now_gb_h']}/{t['traffic_normal_gb_h']} GB/h.",
        f"Revenue at risk now IDR {_m(t['revenue_at_risk_idr_h'])}/h; lost so far IDR {_m(t['revenue_lost_so_far_idr'])}.",
        f"Baseline (MTTR x revenue/h) IDR {_m(t['baseline_revenue_idr'])} vs STEVIA IDR {_m(t['stevia_revenue_idr'])}: "
        f"saving IDR {_m(t['saving_projected_idr'])} projected, IDR {_m(t['saving_realized_idr'])} realized. "
        f"Avg MTTR {t['avg_stevia_mttr_h']} h vs baseline {t['avg_baseline_mttr_h']} h; {t['faster_count']} faster, {t['slower_count']} slower.",
        "",
        "| Site | Fault | State | Baseline MTTR h | STEVIA MTTR h | Revenue/h | Saving |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in m["tasks"]:
        lines.append(f"| {r['site_id']} {r['site_name']} | {r['fault']} | {r['state']} | {r['baseline_mttr_h']} | "
                     f"{r['stevia_mttr_h']}{' (ETA)' if r['projected'] else ''} | {_m(r['revenue_idr_h'])} | {_m(r['saving_idr'])} |")
    return "\n".join(lines)


@tool
def remote_reset_site(incident_id: str, site_id: str) -> str:
    """Execute a remote BBU reset from the NOC on a site with a remotely fixable alarm (BBU_HANG). State-changing: requires approval.

    Args:
        incident_id: Incident id.
        site_id: Site id to reset.
    """
    return operations.remote_reset(incident_id, site_id)["message"]


@tool
def dispatch_field_teams(incident_id: str) -> str:
    """Dispatch the latest prioritized plan to the field teams as work orders. State-changing: requires approval.

    Args:
        incident_id: Incident id.
    """
    try:
        res = operations.commit_dispatch(incident_id)
    except Exception as exc:  # noqa: BLE001
        return f"Dispatch failed: {exc}"
    lines = [f"Dispatched {res['work_orders']} work orders (plan {res['plan_id']})"
             + (f"; remote resets executed: {', '.join(res['remote_resets'])}" if res.get("remote_resets") else "") + ":"]
    teams = data.load_teams()
    for tid, stops in res["teams"].items():
        lines.append(f"- {teams[tid]['name']}: " + " -> ".join(stops))
    return "\n".join(lines)


@tool
def mark_site_restored(incident_id: str, site_id: str, note: str = "") -> str:
    """Record that a site has been confirmed restored (e.g. field team report or PLN power back). State-changing: requires approval.

    Args:
        incident_id: Incident id.
        site_id: Site id.
        note: Optional confirmation note.
    """
    try:
        return operations.mark_restored(incident_id, site_id, note)["message"]
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"
