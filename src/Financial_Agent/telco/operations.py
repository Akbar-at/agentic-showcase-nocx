"""State-changing NOC operations: dispatch, remote reset, restore, clock.

Shared by the agent tools (behind human approval) and the web console.
"""

from __future__ import annotations

from typing import Any

from Financial_Agent.telco import data, engine


def commit_dispatch(incident_id: str, plan: dict | None = None, include_remote: bool = True) -> dict[str, Any]:
    """Commit a plan's field routes as the dispatched work orders."""
    plan = plan or data.load_latest_plan(incident_id)
    if not plan:
        raise ValueError(f"No plan exists for {incident_id}. Run prioritize_incident_sites first.")
    state = data.get_state(incident_id)
    if plan.get("now_min") != state["clock_min"]:
        # Plan is stale (clock moved): rebuild it at the current clock with the same settings.
        plan = engine.plan_incident(incident_id, weights=plan.get("weights"), team_ids=plan.get("teams_used"))
        state = data.get_state(incident_id)
    stops: dict[str, list[dict]] = {}
    for r in plan["tasks"]:
        if r["action"] not in ("DISPATCH", "IN_PROGRESS"):
            continue
        stops.setdefault(r["team_id"], []).append({
            "task_id": r["task_id"], "site_id": r["site_id"], "restores_sites": r["affected_sites"],
            "depart_h": r["start_h"], "arrival_h": r["arrival_h"], "finish_h": r["restore_h"],
            "travel_km": r["travel_km"], "priority": r["priority"],
        })
    for v in stops.values():
        v.sort(key=lambda x: x["depart_h"])
    # Approving the plan also approves its remote resets (no truck roll).
    remote_done = []
    if include_remote:
        for r in plan["tasks"]:
            if r["action"] == "REMOTE_RESET":
                res = remote_reset(incident_id, r["site_id"])
                if res.get("ok"):
                    remote_done.append(r["site_id"])
        state = data.get_state(incident_id)
    # Freeze the naive-strategy comparison at decision time, so the outcome
    # still shows the value of the decision after the incident has progressed.
    if not state.get("comparison_at_dispatch"):
        try:
            c = engine.compare_strategies(incident_id)
            state["comparison_at_dispatch"] = {"at_min": state["clock_min"], "now_clock": c["now_clock"],
                                               "results": c["results"], "savings_vs": c["savings_vs"]}
        except Exception:  # noqa: BLE001
            pass
    state["dispatch"] = {"plan_id": plan["plan_id"], "dispatched_at_min": state["clock_min"], "stops": stops}
    n = sum(len(v) for v in stops.values())
    data.log_event(state, "dispatch", f"Dispatched {n} work orders to {len(stops)} teams (plan {plan['plan_id']})")
    data.save_state(state)
    plan["dispatched"] = True
    data.save_plan(plan)
    return {"plan_id": plan["plan_id"], "work_orders": n, "remote_resets": remote_done, "teams": {
        tid: [f"{s['site_id']} ({s['priority']}, arrive {data.clock_str(data.load_incident(incident_id), s['arrival_h'])})"
              for s in v] for tid, v in stops.items()}}


def remote_reset(incident_id: str, site_id: str) -> dict[str, Any]:
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    catalog = data.load_fault_catalog()
    alarms = [a for a in data.active_alarms(incident, state)
              if a["site_id"] == site_id and catalog[a["fault"]].get("remote_fixable")]
    if not alarms:
        return {"ok": False, "message": f"{site_id} has no active remotely fixable alarm in {incident_id}."}
    state.setdefault("remote_actions", {})[site_id] = {"at_min": state["clock_min"], "result": "success"}
    state.setdefault("restored_sites", {})[site_id] = state["clock_min"] + 15
    data.log_event(state, "remote_reset", f"Remote BBU reset on {site_id}: success, cells back in ~15 min")
    data.save_state(state)
    return {"ok": True, "message": f"Remote reset executed on {site_id}. Cells expected back on air by "
                                   f"{data.clock_str(incident, (state['clock_min'] + 15) / 60.0)}."}


def mark_restored(incident_id: str, site_id: str, note: str = "") -> dict[str, Any]:
    data.get_site(site_id)
    state = data.get_state(incident_id)
    state.setdefault("restored_sites", {})[site_id] = state["clock_min"]
    data.log_event(state, "restored", f"{site_id} confirmed restored{': ' + note if note else ''}")
    data.save_state(state)
    return {"ok": True, "message": f"{site_id} marked restored at clock {state['clock_min']} min."}


def advance_clock(incident_id: str, minutes: int) -> dict[str, Any]:
    state = data.get_state(incident_id)
    state["clock_min"] = int(state["clock_min"]) + int(minutes)
    data.log_event(state, "clock", f"Clock advanced by {minutes} min")
    data.save_state(state)
    restored = engine.apply_dispatch_progress(incident_id)
    return {"clock_min": state["clock_min"], "auto_restored": restored}


def inject_next(incident_id: str) -> dict[str, Any]:
    """Apply the next scripted alarm injection (new alarm arriving mid-incident)."""
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    pending = [i for i in incident.get("injections", []) if i["injection_id"] not in state["applied_injections"]]
    if not pending:
        return {"ok": False, "message": "No more scripted alarms for this incident."}
    inj = pending[0]
    state["clock_min"] = max(int(state["clock_min"]), int(inj["at_min"]))
    state["applied_injections"].append(inj["injection_id"])
    data.log_event(state, "new_alarm", f"NEW ALARM: {inj['title']}")
    data.save_state(state)
    restored = engine.apply_dispatch_progress(incident_id)
    return {"ok": True, "injection": inj, "clock_min": state["clock_min"], "auto_restored": restored,
            "message": f"New alarm at {data.clock_str(incident, state['clock_min'] / 60.0)}: {inj['title']}"}


def status(incident_id: str) -> dict[str, Any]:
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    pending = [i["title"] for i in incident.get("injections", []) if i["injection_id"] not in state["applied_injections"]]
    return {
        "incident_id": incident_id, "title": incident["title"],
        "clock_now": data.clock_str(incident, state["clock_min"] / 60.0), "clock_min": state["clock_min"],
        "active_alarms": len(data.active_alarms(incident, state)),
        "restored_sites": state.get("restored_sites", {}),
        "remote_actions": state.get("remote_actions", {}),
        "dispatched_plan": (state.get("dispatch") or {}).get("plan_id"),
        "scripted_alarms_pending": len(pending),
        "recent_events": state.get("events", [])[-8:],
    }
