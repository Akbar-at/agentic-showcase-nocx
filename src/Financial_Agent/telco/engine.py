"""Deterministic incident site-fix prioritization engine.

The LLM agent never does this math itself: it calls the tools that wrap this
module, so every ranking is repeatable and auditable.

Pipeline
--------
1. ``build_tasks``  - correlate active alarms into fix tasks (one per site
   fault). A fault on a transmission hub also takes its downstream sites
   down, so the hub task carries their impact (root-cause correlation).
2. Business impact - for every affected site, revenue at risk, churn
   exposure and enterprise SLA exposure per outage hour (IDR), driven by the
   site's traffic profile at that time of day.
3. Routing - assign dispatchable tasks to compatible field teams and order
   each team's route to minimise the total (weighted) business impact,
   counting travel time between sites (distance-aware). A greedy
   value-per-hour heuristic builds the routes; a local search (relocate and
   swap moves) improves them against the exact objective.
4. Priority scale - each task gets an impact score, a distance-aware fix
   score (impact per hour of field work) and a P1..P4 band, plus plain
   language reasons.
5. Comparison - the same incident is simulated with naive strategies
   (FIFO, nearest-first, traffic-only) to quantify the bottom line.
"""

from __future__ import annotations

import contextvars
import math
import uuid
from functools import lru_cache
from typing import Any

from Financial_Agent.telco import data

STEP_H = 1.0 / 12.0          # 5-minute integration grid
HORIZON_H = 36.0             # integration horizon (hours since detection)
UNRESOLVED_CAP_H = 12.0      # outage length assumed for tasks nobody can fix

TX_FAULTS = {"FIBER_CUT", "MW_LINK_DOWN"}
STRATEGIES = ("optimized", "fifo", "nearest", "traffic_only")
STRATEGY_LABELS = {
    "optimized": "STEVIA plan (impact + distance)",
    "fifo": "First-come-first-served",
    "nearest": "Nearest site first",
    "traffic_only": "Traffic-only ranking",
}


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def haversine_km(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp, dl = p2 - p1, math.radians(b_lon - a_lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


# Region of the incident being solved (Jakarta vs North Sumatra): selects the
# road factor and average travel speed. Set by _solve() for each computation.
_REGION: contextvars.ContextVar[str] = contextvars.ContextVar("telco_region", default="JKT")


def region_params(region: str | None = None) -> dict:
    a = data.load_assumptions()
    regions = a.get("regions", {})
    r = regions.get(region or _REGION.get(), {})
    return {"road_factor": float(r.get("road_factor", a["road_factor"])),
            "avg_speed_kmh": float(r.get("avg_speed_kmh", a["avg_speed_kmh"]))}


def _speed() -> float:
    return region_params()["avg_speed_kmh"]


def _point_key(p: tuple[float, float]) -> str:
    return f"{p[0]:.5f},{p[1]:.5f}"


def real_road_km(a: tuple[float, float], b: tuple[float, float]) -> float | None:
    """Road distance along the route a team would actually drive (GraphHopper /
    OpenStreetMap, from data/telco/road_matrix.json), or None if not fetched."""
    hit = data.load_road_matrix().get(f"{_point_key(a)}>{_point_key(b)}")
    return float(hit[0]) if hit else None


def road_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Driving distance a -> b: the real road route when it is in the road
    matrix, otherwise straight line x the region's road factor."""
    real = real_road_km(a, b)
    if real is not None:
        return real
    return haversine_km(a[0], a[1], b[0], b[1]) * region_params()["road_factor"]


def travel_h(a: tuple[float, float], b: tuple[float, float]) -> float:
    return road_km(a, b) / _speed()


# ---------------------------------------------------------------------------
# Business impact curves
# ---------------------------------------------------------------------------

def default_weights() -> dict[str, float]:
    return dict(data.load_assumptions()["default_weights"])


def _merge_weights(weights: dict | None) -> dict[str, float]:
    w = default_weights()
    for k, v in (weights or {}).items():
        if k in w and v is not None:
            w[k] = float(v)
    return w


def site_rates(site: dict, hour_of_day: float, impact: float = 1.0) -> dict[str, float]:
    """Business exposure per outage hour (IDR/h) for a site at an hour of day."""
    a = data.load_assumptions()
    profile = a["traffic_profiles"][site["profile"]]
    h = int(hour_of_day) % 24
    share = profile[h] / float(sum(profile))
    peak_ratio = profile[h] / float(max(profile))
    uncovered = 1.0 - float(site["neighbor_coverage"])

    traffic_gb_h = site["daily_traffic_gb"] * share
    revenue = traffic_gb_h * a["revenue_per_gb_idr"] * impact * uncovered

    subs_affected = site["subscribers"] * peak_ratio * impact * uncovered
    churn_p = a["churn_prob_per_outage_hour_base"] + a["churn_prob_per_outage_hour_per_repeat"] * site["outages_30d"]
    # Customer value: churn is valued per subscriber segment (HVC / MVC / LVC).
    seg = site.get("segments") or {"MVC": 1.0}
    seg_arpu = a.get("segment_arpu_month_idr", {})
    churn = sum(subs_affected * share * churn_p * seg_arpu.get(k, a["arpu_month_idr"]) * a["customer_lifetime_months"]
                for k, share in seg.items())

    sla = site["enterprise_customers"] * a["sla_penalty_per_enterprise_per_hour_idr"] * impact
    return {
        "revenue": revenue,
        "churn": churn,
        "sla": sla,
        "subscribers": subs_affected,
        "traffic_gb_h": traffic_gb_h * impact,
        "subs_hvc": subs_affected * seg.get("HVC", 0.0),
        "subs_mvc": subs_affected * seg.get("MVC", 0.0),
        "subs_lvc": subs_affected * seg.get("LVC", 0.0),
    }


@lru_cache(maxsize=4096)
def _site_cum_curves(incident_id: str, site_id: str) -> dict[str, list[float]]:
    """Cumulative exposure (impact = 1) on the 5-minute grid from t = 0."""
    incident = data.load_incident(incident_id)
    site = data.get_site(site_id)
    n = int(HORIZON_H / STEP_H) + 1
    keys = ("revenue", "churn", "sla", "subscribers")
    cum = {k: [0.0] * n for k in keys}
    for i in range(1, n):
        t_mid = (i - 0.5) * STEP_H
        r = site_rates(site, data.clock_hour(incident, t_mid))
        for k in keys:
            cum[k][i] = cum[k][i - 1] + r[k] * STEP_H
    return cum


def _cum_at(arr: list[float], t_h: float) -> float:
    if t_h <= 0:
        return 0.0
    x = t_h / STEP_H
    i = int(x)
    if i >= len(arr) - 1:
        return arr[-1]
    frac = x - i
    return arr[i] + (arr[i + 1] - arr[i]) * frac


def potential_horizon_h() -> float:
    return float(data.load_assumptions().get("potential_impact_horizon_h", 4.0))


def _window_impact(incident_id: str, site_id: str, impact: float, start_h: float, end_h: float) -> dict[str, float]:
    """Business impact (IDR) a site accumulates while down between start_h and end_h."""
    out = {"revenue": 0.0, "churn": 0.0, "sla": 0.0}
    if end_h <= start_h:
        return out
    cum = _site_cum_curves(incident_id, site_id)
    for k in out:
        out[k] = impact * (_cum_at(cum[k], end_h) - _cum_at(cum[k], start_h))
    return out


def potential_impact(incident_id: str, affected: list[dict], now_h: float, horizon_h: float) -> dict[str, float]:
    """Potential impact: what the affected sites cost over the next horizon_h hours
    if nothing is fixed. Sites still on battery only count from depletion."""
    tot = {"revenue": 0.0, "churn": 0.0, "sla": 0.0}
    end = now_h + horizon_h
    for aff in affected:
        w = _window_impact(incident_id, aff["site_id"], aff["impact"], max(now_h, aff["down_at_h"]), end)
        for k in tot:
            tot[k] += w[k]
    return {**{k: round(v) for k, v in tot.items()}, "total": round(sum(tot.values())), "horizon_h": horizon_h}


# ---------------------------------------------------------------------------
# Task building (alarm correlation)
# ---------------------------------------------------------------------------

def build_tasks(incident: dict, state: dict) -> list[dict]:
    """Correlate the active alarms into fix tasks."""
    catalog = data.load_fault_catalog()
    sites = data.load_sites()
    alarms = data.active_alarms(incident, state)
    restored = state.get("restored_sites", {})
    blocked = {b["site_id"]: b["reason"] for b in incident.get("blocked_sites", [])}

    tasks: list[dict] = []
    covered_by_hub: dict[str, str] = {}

    for alarm in alarms:
        fault = alarm["fault"]
        if fault == "SITE_ISOLATED":
            continue
        f = catalog[fault]
        site = sites[alarm["site_id"]]
        raised_h = alarm.get("raised_min", 0) / 60.0
        battery = alarm.get("battery_remaining_h") if f.get("battery_backed") else None
        down_at = raised_h + (battery or 0.0)

        affected = [{"site_id": site["site_id"], "impact": float(f["impact"]), "down_at_h": down_at}]
        if site.get("is_hub") and f["impact"] >= 1.0:
            for child in site.get("downstream", []):
                if child in restored:
                    continue
                affected.append({"site_id": child, "impact": 1.0, "down_at_h": down_at})
                covered_by_hub[child] = site["site_id"]

        tasks.append({
            "task_id": f"{site['site_id']}:{fault}",
            "alarm_id": alarm["alarm_id"],
            "site_id": site["site_id"],
            "fault": fault,
            "fault_label": f["label"],
            "domain": f["domain"],
            "sop": f.get("sop"),
            "repair_h": float(f["repair_h"]),
            "remote_fixable": bool(f.get("remote_fixable")),
            "remote_h": float(f.get("remote_h", 0.25)),
            "raised_h": raised_h,
            "battery_remaining_h": battery,
            "down_at_h": down_at,
            "affected": affected,
            "blocked_reason": blocked.get(site["site_id"]),
            "note": alarm.get("note"),
        })

    # Orphan "site isolated" alarms (no faulty hub found): investigate the
    # transmission link at the site itself.
    for alarm in alarms:
        if alarm["fault"] != "SITE_ISOLATED" or alarm["site_id"] in covered_by_hub:
            continue
        site = sites[alarm["site_id"]]
        f = catalog["MW_LINK_DOWN"]
        raised_h = alarm.get("raised_min", 0) / 60.0
        tasks.append({
            "task_id": f"{site['site_id']}:SITE_ISOLATED",
            "alarm_id": alarm["alarm_id"],
            "site_id": site["site_id"],
            "fault": "SITE_ISOLATED",
            "fault_label": "Site isolated - transmission investigation",
            "domain": "transmission",
            "sop": "SOP-TX-003",
            "repair_h": float(f["repair_h"]),
            "remote_fixable": False,
            "remote_h": 0.25,
            "raised_h": raised_h,
            "battery_remaining_h": None,
            "down_at_h": raised_h,
            "affected": [{"site_id": site["site_id"], "impact": 1.0, "down_at_h": raised_h}],
            "blocked_reason": blocked.get(site["site_id"]),
            "note": None,
        })

    for t in tasks:
        t["is_critical"] = any(sites[a["site_id"]].get("critical") for a in t["affected"])
        t["isolated_alarm_count"] = len(t["affected"]) - 1
    return tasks


# ---------------------------------------------------------------------------
# Scheduling and evaluation
# ---------------------------------------------------------------------------

def _site_loc(site_id: str) -> tuple[float, float]:
    s = data.get_site(site_id)
    return (s["lat"], s["lon"])


def _compatible(team: dict, task: dict) -> bool:
    return task["domain"] in team["capabilities"]


def schedule_routes(
    routes: dict[str, list[dict]],
    starts: dict[str, dict],
) -> dict[str, dict]:
    """Timings for every routed task. Returns {task_id: timing}."""
    a = data.load_assumptions()
    out: dict[str, dict] = {}
    for team_id, route in routes.items():
        st = starts[team_id]
        loc = (st["lat"], st["lon"])
        t = st["t_h"]
        first = True
        for task in route:
            dest = _site_loc(task["site_id"])
            km = road_km(loc, dest)
            depart = t
            if first and st.get("at_depot"):
                t += float(a["dispatch_prep_h"])
            arrival = t + km / _speed()
            finish = arrival + task["repair_h"]
            out[task["task_id"]] = {
                "team_id": team_id, "depart_h": depart, "arrival_h": arrival,
                "finish_h": finish, "travel_km": km,
                "travel_h": arrival - depart,
            }
            t, loc, first = finish, dest, False
    return out


def evaluate(
    incident: dict,
    tasks: list[dict],
    finish_by_task: dict[str, float | None],
    weights: dict[str, float],
) -> dict[str, Any]:
    """Business impact of a schedule. Sites hit by several tasks are restored
    when the last of them is fixed."""
    sites = data.load_sites()
    outage: dict[str, dict] = {}
    for task in tasks:
        fin = finish_by_task.get(task["task_id"])
        for aff in task["affected"]:
            o = outage.setdefault(aff["site_id"], {"down": aff["down_at_h"], "restore": -1.0,
                                                   "impact": 0.0, "unresolved": False})
            o["down"] = min(o["down"], aff["down_at_h"])
            o["impact"] = max(o["impact"], aff["impact"])
            if fin is None:
                o["unresolved"] = True
                o["restore"] = max(o["restore"], o["down"] + UNRESOLVED_CAP_H)
            else:
                o["restore"] = max(o["restore"], fin)

    tot = {"revenue": 0.0, "churn": 0.0, "sla": 0.0, "subscribers": 0.0}
    weighted = 0.0
    critical_outage_h = 0.0
    per_site = {}
    for sid, o in outage.items():
        if o["restore"] <= o["down"]:
            per_site[sid] = {**o, "outage_h": 0.0}
            continue
        cum = _site_cum_curves(incident["incident_id"], sid)
        comp = {k: o["impact"] * (_cum_at(cum[k], o["restore"]) - _cum_at(cum[k], o["down"])) for k in tot}
        for k in tot:
            tot[k] += comp[k]
        w = (weights["revenue"] * comp["revenue"] + weights["churn"] * comp["churn"]
             + weights["sla"] * comp["sla"])
        outage_h = o["restore"] - o["down"]
        if sites[sid].get("critical"):
            # Policy penalty: steers the plan, not counted as money lost.
            w += weights["critical_penalty_idr_h"] * o["impact"] * outage_h
            critical_outage_h += outage_h
        weighted += w
        per_site[sid] = {**o, "outage_h": outage_h}

    return {
        "revenue_lost_idr": tot["revenue"],
        "churn_exposure_idr": tot["churn"],
        "sla_penalty_idr": tot["sla"],
        "total_impact_idr": tot["revenue"] + tot["churn"] + tot["sla"],
        "subscriber_hours": tot["subscribers"],
        "critical_outage_h": critical_outage_h,
        "weighted_cost": weighted,
        "per_site": per_site,
    }


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

def _instant_rate(incident: dict, task: dict, t_h: float, weights: dict[str, float]) -> float:
    sites = data.load_sites()
    total = 0.0
    for aff in task["affected"]:
        s = sites[aff["site_id"]]
        r = site_rates(s, data.clock_hour(incident, max(t_h, aff["down_at_h"])), aff["impact"])
        v = weights["revenue"] * r["revenue"] + weights["churn"] * r["churn"] + weights["sla"] * r["sla"]
        if s.get("critical"):
            v += weights["critical_penalty_idr_h"] * aff["impact"]
        total += v
    return total


def _greedy(incident, tasks, teams, starts, weights) -> dict[str, list[dict]]:
    a = data.load_assumptions()
    speed = _speed()
    routes = {tid: [] for tid in teams}
    state = {tid: {"loc": (starts[tid]["lat"], starts[tid]["lon"]), "t": starts[tid]["t_h"],
                   "first": bool(starts[tid].get("at_depot"))} for tid in teams}
    pending = list(tasks)
    while pending:
        best, best_score = None, -1.0
        for tid, team in teams.items():
            st = state[tid]
            for task in pending:
                if not _compatible(team, task):
                    continue
                prep = float(a["dispatch_prep_h"]) if st["first"] else 0.0
                arrival = st["t"] + prep + road_km(st["loc"], _site_loc(task["site_id"])) / speed
                finish = arrival + task["repair_h"]
                rate = _instant_rate(incident, task, st["t"], weights)
                slack = task["down_at_h"] - finish
                if slack > 0:  # battery still running: urgency grows as slack shrinks
                    rate *= 1.0 / (1.0 + slack)
                score = rate / max(finish - st["t"], 1e-6)
                if score > best_score:
                    best, best_score = (tid, task, finish), score
        if best is None:
            break
        tid, task, finish = best
        routes[tid].append(task)
        state[tid].update(loc=_site_loc(task["site_id"]), t=finish, first=False)
        pending.remove(task)
    return routes


def _route_cost(incident, tasks, fixed_finish, routes, starts, weights) -> float:
    sched = schedule_routes(routes, starts)
    finish = dict(fixed_finish)
    finish.update({k: v["finish_h"] for k, v in sched.items()})
    return evaluate(incident, tasks, finish, weights)["weighted_cost"]


def _local_search(incident, all_tasks, fixed_finish, routes, teams, starts, weights, max_passes=40):
    best = _route_cost(incident, all_tasks, fixed_finish, routes, starts, weights)
    team_ids = list(routes)
    for _ in range(max_passes):
        improved = False
        # Relocate moves.
        for ta in team_ids:
            for i in range(len(routes[ta])):
                task = routes[ta][i]
                for tb in team_ids:
                    if not _compatible(teams[tb], task):
                        continue
                    for j in range(len(routes[tb]) + (0 if ta == tb else 1)):
                        if ta == tb and j == i:
                            continue
                        cand = {k: list(v) for k, v in routes.items()}
                        moved = cand[ta].pop(i)
                        cand[tb].insert(j, moved)
                        c = _route_cost(incident, all_tasks, fixed_finish, cand, starts, weights)
                        if c < best - 1e-6:
                            routes, best, improved = cand, c, True
                            break
                    if improved:
                        break
                if improved:
                    break
            if improved:
                break
        if improved:
            continue
        # Swap moves between teams.
        for x, ta in enumerate(team_ids):
            for tb in team_ids[x + 1:]:
                for i, t1 in enumerate(routes[ta]):
                    for j, t2 in enumerate(routes[tb]):
                        if not (_compatible(teams[tb], t1) and _compatible(teams[ta], t2)):
                            continue
                        cand = {k: list(v) for k, v in routes.items()}
                        cand[ta][i], cand[tb][j] = t2, t1
                        c = _route_cost(incident, all_tasks, fixed_finish, cand, starts, weights)
                        if c < best - 1e-6:
                            routes, best, improved = cand, c, True
                            break
                    if improved:
                        break
                if improved:
                    break
            if improved:
                break
        if not improved:
            break
    return routes


def _dispatch_queue(tasks, teams, starts, order_key) -> dict[str, list[dict]]:
    """Assign tasks in a fixed order to the compatible team that frees up first."""
    a = data.load_assumptions()
    speed = _speed()
    routes = {tid: [] for tid in teams}
    st = {tid: {"loc": (starts[tid]["lat"], starts[tid]["lon"]), "t": starts[tid]["t_h"],
                "first": bool(starts[tid].get("at_depot"))} for tid in teams}
    for task in sorted(tasks, key=order_key):
        options = [tid for tid in teams if _compatible(teams[tid], task)]
        if not options:
            continue
        tid = min(options, key=lambda x: st[x]["t"])
        prep = float(a["dispatch_prep_h"]) if st[tid]["first"] else 0.0
        arrival = st[tid]["t"] + prep + road_km(st[tid]["loc"], _site_loc(task["site_id"])) / speed
        routes[tid].append(task)
        st[tid].update(loc=_site_loc(task["site_id"]), t=arrival + task["repair_h"], first=False)
    return routes


def _nearest(tasks, teams, starts) -> dict[str, list[dict]]:
    a = data.load_assumptions()
    speed = _speed()
    routes = {tid: [] for tid in teams}
    st = {tid: {"loc": (starts[tid]["lat"], starts[tid]["lon"]), "t": starts[tid]["t_h"],
                "first": bool(starts[tid].get("at_depot")), "done": False} for tid in teams}
    pending = list(tasks)
    while pending:
        free = [tid for tid in teams if not st[tid]["done"]]
        if not free:
            break
        tid = min(free, key=lambda x: st[x]["t"])
        options = [t for t in pending if _compatible(teams[tid], t)]
        if not options:
            st[tid]["done"] = True
            continue
        task = min(options, key=lambda t: road_km(st[tid]["loc"], _site_loc(t["site_id"])))
        prep = float(a["dispatch_prep_h"]) if st[tid]["first"] else 0.0
        arrival = st[tid]["t"] + prep + road_km(st[tid]["loc"], _site_loc(task["site_id"])) / speed
        routes[tid].append(task)
        st[tid].update(loc=_site_loc(task["site_id"]), t=arrival + task["repair_h"], first=False)
        pending.remove(task)
    return routes


# ---------------------------------------------------------------------------
# Plan building
# ---------------------------------------------------------------------------

def _team_starts(incident: dict, team_ids: list[str], now_h: float,
                 locked: dict[str, dict]) -> dict[str, dict]:
    depots = data.load_depots()
    teams = data.load_teams()
    starts = {}
    for tid in team_ids:
        if tid in locked:
            lk = locked[tid]
            loc = _site_loc(lk["site_id"])
            starts[tid] = {"lat": loc[0], "lon": loc[1], "t_h": max(now_h, lk["finish_h"]), "at_depot": False}
        else:
            d = depots[teams[tid]["depot_id"]]
            starts[tid] = {"lat": d["lat"], "lon": d["lon"], "t_h": now_h, "at_depot": True}
    return starts


def _dispatch_progress(state: dict, now_h: float) -> tuple[dict[str, dict], list[dict]]:
    """From the dispatched plan: in-progress task per team and completed stops."""
    locked: dict[str, dict] = {}
    completed: list[dict] = []
    dispatch = state.get("dispatch")
    if not dispatch:
        return locked, completed
    for tid, stops in dispatch.get("stops", {}).items():
        for stop in stops:
            if stop["finish_h"] <= now_h:
                completed.append(stop)
            elif stop["depart_h"] <= now_h:
                locked[tid] = stop
                break
            else:
                break
    return locked, completed


def apply_dispatch_progress(incident_id: str) -> list[str]:
    """Mark sites restored for every dispatched stop finished by the clock."""
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    now_h = state["clock_min"] / 60.0
    _, completed = _dispatch_progress(state, now_h)
    newly = []
    for stop in completed:
        for sid in stop.get("restores_sites", [stop["site_id"]]):
            if sid not in state["restored_sites"]:
                state["restored_sites"][sid] = round(stop["finish_h"] * 60)
                newly.append(sid)
    if newly:
        data.log_event(state, "restored", f"Field work completed, restored: {', '.join(newly)}")
        data.save_state(state)
    _ = incident
    return newly


def _routes_for(strategy, incident, tasks, teams, starts, weights, fixed_finish, all_tasks):
    if strategy == "optimized":
        # Multi-start: improve the greedy plan and every naive plan with local
        # search, keep the cheapest. Guarantees the agent plan is never worse
        # than a baseline on the weighted objective.
        seeds = [_greedy(incident, tasks, teams, starts, weights)]
        for s in ("fifo", "nearest", "traffic_only"):
            seeds.append(_routes_for(s, incident, tasks, teams, starts, weights, fixed_finish, all_tasks))
        best, best_cost = None, float("inf")
        for seed in seeds:
            r = _local_search(incident, all_tasks, fixed_finish, seed, teams, starts, weights)
            c = _route_cost(incident, all_tasks, fixed_finish, r, starts, weights)
            if c < best_cost - 1e-6:
                best, best_cost = r, c
        return best
    if strategy == "fifo":
        return _dispatch_queue(tasks, teams, starts, lambda t: (t["raised_h"], t["task_id"]))
    if strategy == "traffic_only":
        sites = data.load_sites()
        return _dispatch_queue(tasks, teams, starts,
                               lambda t: (-sites[t["site_id"]]["daily_traffic_gb"], t["task_id"]))
    if strategy == "nearest":
        return _nearest(tasks, teams, starts)
    raise ValueError(f"Unknown strategy '{strategy}'. Use one of {STRATEGIES}")


def _solve(incident_id: str, strategy: str, now_min: int | None, weights: dict | None,
           team_ids: list[str] | None) -> dict[str, Any]:
    incident = data.load_incident(incident_id)
    _REGION.set(incident.get("region_code", "JKT"))
    state = data.get_state(incident_id)
    if now_min is not None:
        state["clock_min"] = int(now_min)
    now_h = state["clock_min"] / 60.0
    w = _merge_weights(weights)
    all_teams = data.load_teams()
    team_ids = [t for t in (team_ids or incident["available_teams"]) if t in all_teams]
    teams = {tid: all_teams[tid] for tid in team_ids}

    locked, completed = _dispatch_progress(state, now_h)
    done_sites = {sid for stop in completed for sid in stop.get("restores_sites", [stop["site_id"]])}
    eff_state = dict(state)
    eff_state["restored_sites"] = {**state.get("restored_sites", {}), **{s: 0 for s in done_sites}}
    tasks = build_tasks(incident, eff_state)
    locked = {tid: lk for tid, lk in locked.items() if tid in teams}
    locked_ids = {lk["task_id"] for lk in locked.values()}
    by_id = {t["task_id"]: t for t in tasks}

    # Remote-first: NOC resets remotely; blocked sites cannot be dispatched.
    fixed_finish: dict[str, float | None] = {}
    remote, blocked, dispatchable, unassignable = [], [], [], []
    for t in tasks:
        if t["task_id"] in locked_ids:
            continue
        if t["remote_fixable"] and t["site_id"] not in state.get("remote_actions", {}):
            remote.append(t)
            fixed_finish[t["task_id"]] = max(now_h, t["raised_h"]) + t["remote_h"]
        elif t["blocked_reason"]:
            blocked.append(t)
            fixed_finish[t["task_id"]] = None
        elif not any(_compatible(tm, t) for tm in teams.values()):
            unassignable.append(t)
            fixed_finish[t["task_id"]] = None
        else:
            dispatchable.append(t)
    for tid, lk in locked.items():
        if lk["task_id"] in by_id:
            fixed_finish[lk["task_id"]] = lk["finish_h"]

    starts = _team_starts(incident, team_ids, now_h, locked)
    routes = _routes_for(strategy, incident, dispatchable, teams, starts, w, fixed_finish, tasks)
    sched = schedule_routes(routes, starts)
    finish = dict(fixed_finish)
    finish.update({k: v["finish_h"] for k, v in sched.items()})
    ev = evaluate(incident, tasks, finish, w)

    return {
        "incident": incident, "state": state, "now_h": now_h, "weights": w, "teams": teams,
        "tasks": tasks, "by_id": by_id, "locked": locked, "remote": remote, "blocked": blocked,
        "unassignable": unassignable, "routes": routes, "sched": sched, "starts": starts,
        "finish": finish, "eval": ev,
    }


def _metrics(sol: dict) -> dict[str, Any]:
    ev = sol["eval"]
    sites = data.load_sites()
    now_h = sol["now_h"]
    restore_crit = [o["restore"] for sid, o in ev["per_site"].items()
                    if sites[sid].get("critical") and not o["unresolved"] and o["restore"] > o["down"]]
    restore_all = [o["restore"] for o in ev["per_site"].values() if not o["unresolved"]]
    km = sum(v["travel_km"] for v in sol["sched"].values())
    return {
        "revenue_lost_idr": round(ev["revenue_lost_idr"]),
        "churn_exposure_idr": round(ev["churn_exposure_idr"]),
        "sla_penalty_idr": round(ev["sla_penalty_idr"]),
        "total_impact_idr": round(ev["total_impact_idr"]),
        "subscriber_hours": round(ev["subscriber_hours"]),
        "critical_outage_h": round(ev["critical_outage_h"], 2),
        "critical_sites_restored_by_h": round(max(restore_crit) - now_h, 2) if restore_crit else 0.0,
        "all_restored_by_h": round(max(restore_all) - now_h, 2) if restore_all else 0.0,
        "km_driven": round(km, 1),
        "unresolved_sites": sum(1 for o in ev["per_site"].values() if o["unresolved"]),
    }


def _fmt_idr(v: float) -> str:
    if v >= 1e9:
        return f"IDR {v / 1e9:.2f} bn"
    return f"IDR {v / 1e6:.1f} M"


def plan_incident(
    incident_id: str,
    now_min: int | None = None,
    weights: dict | None = None,
    team_ids: list[str] | None = None,
    strategy: str = "optimized",
    persist: bool = True,
) -> dict[str, Any]:
    """Build the prioritized site fix list for an incident."""
    sol = _solve(incident_id, strategy, now_min, weights, team_ids)
    incident, w, now_h = sol["incident"], sol["weights"], sol["now_h"]
    sites = data.load_sites()
    teams = sol["teams"]
    a = data.load_assumptions()
    bands = a["priority_bands"]
    horizon = potential_horizon_h()

    rows: list[dict] = []

    def base_row(task: dict) -> dict:
        site = sites[task["site_id"]]
        rate = {"revenue": 0.0, "churn": 0.0, "sla": 0.0, "subscribers": 0.0, "traffic_gb_h": 0.0,
                "subs_hvc": 0.0, "subs_mvc": 0.0, "subs_lvc": 0.0}
        for aff in task["affected"]:
            r = site_rates(sites[aff["site_id"]], data.clock_hour(incident, max(now_h, aff["down_at_h"])), aff["impact"])
            for k in rate:
                rate[k] += r[k]
        ttl = task["down_at_h"] - now_h
        return {
            "task_id": task["task_id"], "alarm_id": task["alarm_id"], "site_id": site["site_id"],
            "site_name": site["name"], "area": site["area"], "district": site["district"],
            "lat": site["lat"], "lon": site["lon"], "profile": site["profile"],
            "fault": task["fault"], "fault_label": task["fault_label"], "domain": task["domain"],
            "sop": task["sop"], "repair_h": task["repair_h"],
            "critical": site.get("critical"), "is_critical_task": task["is_critical"],
            "vip": site.get("vip"), "is_hub": site.get("is_hub"),
            "affected_sites": [x["site_id"] for x in task["affected"]],
            "subscribers_affected": round(rate["subscribers"]),
            "segments": {"HVC": round(rate["subs_hvc"]), "MVC": round(rate["subs_mvc"]), "LVC": round(rate["subs_lvc"])},
            "traffic_gb_h": round(rate["traffic_gb_h"], 1),
            "daily_traffic_gb": sum(sites[x["site_id"]]["daily_traffic_gb"] for x in task["affected"]),
            "impact_rate_idr_h": {"revenue": round(rate["revenue"]), "churn": round(rate["churn"]),
                                  "sla": round(rate["sla"]),
                                  "total": round(rate["revenue"] + rate["churn"] + rate["sla"])},
            "potential_impact_idr": potential_impact(incident_id, task["affected"], now_h, horizon),
            "battery_remaining_h": round(ttl, 2) if task["battery_remaining_h"] is not None and ttl > 0 else None,
            "down_now": ttl <= 0,
            "weighted_rate": _instant_rate(incident, task, now_h, w),
        }

    for task in sol["dispatchable_order"] if "dispatchable_order" in sol else []:
        pass  # (kept for clarity; routes below drive the order)

    for tid, route in sol["routes"].items():
        for seq, task in enumerate(route, 1):
            tm = sol["sched"][task["task_id"]]
            row = base_row(task)
            row.update({"action": "DISPATCH", "team_id": tid, "team_name": teams[tid]["name"],
                        "sequence": seq, "start_h": tm["depart_h"], "arrival_h": tm["arrival_h"],
                        "restore_h": tm["finish_h"], "travel_km": round(tm["travel_km"], 1),
                        "work_h": tm["finish_h"] - tm["depart_h"]})
            rows.append(row)
    for tid, lk in sol["locked"].items():
        task = sol["by_id"].get(lk["task_id"])
        if not task:
            continue
        row = base_row(task)
        row.update({"action": "IN_PROGRESS", "team_id": tid, "team_name": teams[tid]["name"],
                    "sequence": 0, "start_h": lk["depart_h"], "arrival_h": lk["arrival_h"],
                    "restore_h": lk["finish_h"], "travel_km": round(lk.get("travel_km", 0.0), 1),
                    "work_h": max(lk["finish_h"] - now_h, 0.05)})
        rows.append(row)
    for task in sol["remote"]:
        row = base_row(task)
        start = max(now_h, task["raised_h"])
        row.update({"action": "REMOTE_RESET", "team_id": None, "team_name": "NOC (remote)",
                    "sequence": 0, "start_h": start, "arrival_h": start,
                    "restore_h": start + task["remote_h"], "travel_km": 0.0, "work_h": task["remote_h"]})
        rows.append(row)
    for task, reason_key in [(t, "blocked") for t in sol["blocked"]] + [(t, "unassignable") for t in sol["unassignable"]]:
        row = base_row(task)
        row.update({"action": "BLOCKED" if reason_key == "blocked" else "NO_CAPABLE_TEAM",
                    "team_id": None, "team_name": None, "sequence": None, "start_h": None,
                    "arrival_h": None, "restore_h": None, "travel_km": None, "work_h": None})
        rows.append(row)

    # Priority scale.
    #  impact_score : business impact per hour (0-100, relative to the worst site)
    #  fix_score    : distance-aware field efficiency = impact per hour of
    #                 travel + repair (0-100, relative to the best field task)
    #  priority_score = mix of both, discounted for sites still on battery.
    mix = a.get("priority_mix", {"impact": 0.6, "efficiency": 0.4})

    def urgency(r):
        if r["battery_remaining_h"]:
            slack = max(r["battery_remaining_h"] - (r["work_h"] or 0.0), 0.0)
            return 1.0 / (1.0 + slack)
        return 1.0

    def efficiency(r):
        work = r["work_h"] if r["work_h"] is not None else 4.0
        return r["weighted_rate"] / max(work, 0.1)

    field = [r for r in rows if r["action"] not in ("REMOTE_RESET",)]
    max_eff = max((efficiency(r) for r in field), default=1.0) or 1.0
    max_rate = max((r["weighted_rate"] for r in rows), default=1.0) or 1.0
    for r in rows:
        u = urgency(r)
        r["impact_score"] = round(100 * r["weighted_rate"] / max_rate)
        r["fix_score"] = min(100, round(100 * efficiency(r) / max_eff))
        r["urgency"] = round(u, 2)
        r["priority_score"] = round(u * (mix["impact"] * r["impact_score"] + mix["efficiency"] * r["fix_score"]))
        urgent_critical = r["is_critical_task"] and (r["down_now"] or (r["battery_remaining_h"] or 99) <= 1.0)
        if (r["priority_score"] >= bands["P1"] or urgent_critical
                or r["action"] in ("IN_PROGRESS", "REMOTE_RESET")):
            r["priority"] = "P1"
        elif r["priority_score"] >= bands["P2"]:
            r["priority"] = "P2"
        elif r["priority_score"] >= bands["P3"]:
            r["priority"] = "P3"
        else:
            r["priority"] = "P4"
        r["reasons"] = _reasons(r, sol)
        r["eta_arrival"] = data.clock_str(incident, r["arrival_h"])
        r["eta_restore"] = data.clock_str(incident, r["restore_h"])
        r["restore_in_h"] = round(r["restore_h"] - now_h, 2) if r["restore_h"] is not None else None
        for k in ("start_h", "arrival_h", "restore_h", "work_h"):
            if r[k] is not None:
                r[k] = round(r[k], 3)
        del r["weighted_rate"]

    order = {"IN_PROGRESS": 0, "REMOTE_RESET": 1, "DISPATCH": 2, "BLOCKED": 3, "NO_CAPABLE_TEAM": 4}
    rows.sort(key=lambda r: (order[r["action"]], r["start_h"] if r["start_h"] is not None else 99,
                             -r["fix_score"]))
    # Fix order: by planned start of work across all teams.
    rows.sort(key=lambda r: (r["action"] in ("BLOCKED", "NO_CAPABLE_TEAM"),
                             r["arrival_h"] if r["arrival_h"] is not None else 99, -r["fix_score"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i

    # Routes for the map.
    depots = data.load_depots()
    route_out = {}
    for tid in teams:
        st = sol["starts"][tid]
        stops = [r for r in rows if r["team_id"] == tid and r["action"] in ("DISPATCH", "IN_PROGRESS")]
        stops.sort(key=lambda r: r["sequence"])
        d = depots[teams[tid]["depot_id"]]
        route_out[tid] = {
            "team_id": tid, "team_name": teams[tid]["name"], "color": teams[tid]["color"],
            "capabilities": teams[tid]["capabilities"], "depot_id": d["depot_id"], "depot_name": d["name"],
            "start": {"lat": st["lat"], "lon": st["lon"]},
            "stops": [{"site_id": r["site_id"], "lat": r["lat"], "lon": r["lon"], "sequence": r["sequence"],
                       "eta_arrival": r["eta_arrival"], "eta_restore": r["eta_restore"],
                       "priority": r["priority"]} for r in stops],
            "km": round(sum(r["travel_km"] or 0 for r in stops), 1),
            "done_at": stops[-1]["eta_restore"] if stops else None,
        }

    affected_ids = {sid for r in rows for sid in r["affected_sites"]}

    # Potential impact over the horizon, each site counted once (a site hit by
    # several tasks keeps its earliest outage and largest impact).
    union: dict[str, dict] = {}
    for r in rows:
        for aff in sol["by_id"][r["task_id"]]["affected"]:
            u = union.setdefault(aff["site_id"], dict(aff))
            u["down_at_h"] = min(u["down_at_h"], aff["down_at_h"])
            u["impact"] = max(u["impact"], aff["impact"])
    pot_now = potential_impact(incident_id, [u for u in union.values() if u["down_at_h"] <= now_h], now_h, horizon)
    pot_risk = potential_impact(incident_id, [u for u in union.values() if u["down_at_h"] > now_h], now_h, horizon)
    potential = {k: pot_now[k] + pot_risk[k] for k in ("revenue", "churn", "sla", "total")}
    potential.update({"horizon_h": horizon, "from_down_now": pot_now["total"], "from_at_risk": pot_risk["total"]})

    summary = {
        "sites_affected": len(affected_ids),
        "tasks": len(rows),
        "sites_down_now": sum(1 for r in rows if r["down_now"]),
        "subscribers_affected": sum(r["subscribers_affected"] for r in rows if r["down_now"]),
        "subscribers_at_risk": sum(r["subscribers_affected"] for r in rows if not r["down_now"]),
        "segments_down": {k: sum(r["segments"][k] for r in rows if r["down_now"]) for k in ("HVC", "MVC", "LVC")},
        "segments_at_risk": {k: sum(r["segments"][k] for r in rows if not r["down_now"]) for k in ("HVC", "MVC", "LVC")},
        "traffic_gb_h_down": round(sum(r["traffic_gb_h"] for r in rows if r["down_now"]), 1),
        "impact_rate_idr_h": sum(r["impact_rate_idr_h"]["total"] for r in rows if r["down_now"]),
        "revenue_rate_idr_h": sum(r["impact_rate_idr_h"]["revenue"] for r in rows if r["down_now"]),
        "churn_rate_idr_h": sum(r["impact_rate_idr_h"]["churn"] for r in rows if r["down_now"]),
        "sla_rate_idr_h": sum(r["impact_rate_idr_h"]["sla"] for r in rows if r["down_now"]),
        "at_risk_rate_idr_h": sum(r["impact_rate_idr_h"]["total"] for r in rows if not r["down_now"]),
        "potential_impact_idr": potential,
        "priority_counts": {p: sum(1 for r in rows if r["priority"] == p) for p in ("P1", "P2", "P3", "P4")},
        "remote_resets": sum(1 for r in rows if r["action"] == "REMOTE_RESET"),
        "blocked": sum(1 for r in rows if r["action"] in ("BLOCKED", "NO_CAPABLE_TEAM")),
        "expected": _metrics(sol),
    }

    plan = {
        "plan_id": f"PLAN-{incident_id}-{uuid.uuid4().hex[:6]}",
        "incident_id": incident_id,
        "title": incident["title"],
        "strategy": strategy,
        "strategy_label": STRATEGY_LABELS[strategy],
        "now_min": sol["state"]["clock_min"],
        "now_clock": data.clock_str(incident, now_h),
        "weights": w,
        "teams_used": list(teams),
        "summary": summary,
        "tasks": rows,
        "routes": route_out,
        "region_code": incident.get("region_code", "JKT"),
        "region_params": region_params(),
        "assumptions_note": "Synthetic data. Impact in IDR per outage hour; travel = real road distance (GraphHopper/OpenStreetMap road matrix, else straight line x road factor) / average regional speed.",
    }
    if persist:
        data.save_plan(plan)
    return plan


def _reasons(r: dict, sol: dict) -> list[str]:
    out = []
    if r["action"] == "REMOTE_RESET":
        out.append("Remote reset from NOC first - no truck roll needed")
    if r["action"] == "BLOCKED":
        task = sol["by_id"][r["task_id"]]
        out.append(f"Not dispatched: {task['blocked_reason']}")
    if r["action"] == "NO_CAPABLE_TEAM":
        out.append(f"No available team has '{r['domain']}' capability")
    if r["action"] == "IN_PROGRESS":
        out.append("Team already on site / en route (locked)")
    if r["critical"]:
        out.append(f"Critical site: {r['critical']}")
    elif r["is_critical_task"]:
        out.append("Restores a critical downstream site")
    if r["is_hub"] and len(r["affected_sites"]) > 1:
        out.append(f"Transmission hub: one fix restores {len(r['affected_sites']) - 1} downstream site(s)")
    if r["battery_remaining_h"] is not None:
        if r["restore_h"] is not None and r["restore_h"] - sol["now_h"] <= r["battery_remaining_h"]:
            out.append(f"On battery ({r['battery_remaining_h']:.1f} h left): genset arrives before depletion - outage avoided")
        else:
            out.append(f"On battery ({r['battery_remaining_h']:.1f} h left): will go down before the team arrives")
    site = data.get_site(r["site_id"])
    if site["outages_30d"] >= 2:
        out.append(f"Repeat failure: {site['outages_30d']} outages in 30 days (churn risk)")
    if site["enterprise_customers"] >= 15:
        out.append(f"{site['enterprise_customers']} enterprise customers under SLA")
    if site.get("vip") and not r["critical"]:
        out.append("VIP / premium area")
    if r["impact_rate_idr_h"]["total"] > 0:
        out.append(f"Business impact {_fmt_idr(r['impact_rate_idr_h']['total'])}/h, "
                   f"{r['subscribers_affected']:,} subscribers")
    if r["fault"] in ("RRU_FAULT", "VSWR_DEGRADED"):
        out.append("Partial outage - neighbours carry part of the traffic")
    if r["action"] == "DISPATCH" and r["travel_km"] is not None:
        if r["sequence"] == 1:
            prev = "depot" if sol["starts"][r["team_id"]].get("at_depot") else "the team's current job"
        else:
            prev = "previous stop"
        out.append(f"{r['travel_km']} km from {prev} ({r['team_name']})")
    return out


# ---------------------------------------------------------------------------
# Strategy comparison (bottom-line proof)
# ---------------------------------------------------------------------------

def compare_strategies(
    incident_id: str,
    now_min: int | None = None,
    weights: dict | None = None,
    team_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Simulate the same incident with every strategy and compare outcomes."""
    results = {}
    timelines = {}
    horizon = 0.0
    sols = {}
    for s in STRATEGIES:
        sol = _solve(incident_id, s, now_min, weights, team_ids)
        sols[s] = sol
        results[s] = {"label": STRATEGY_LABELS[s], **_metrics(sol)}
        rest = [o["restore"] for o in sol["eval"]["per_site"].values() if not o["unresolved"]]
        horizon = max(horizon, max(rest, default=sol["now_h"]))

    # Cumulative business impact over time (15-minute steps).
    any_sol = sols["optimized"]
    incident = any_sol["incident"]
    t0 = 0.0
    steps = [round(t0 + i * 0.25, 2) for i in range(int((horizon - t0) / 0.25) + 2)]
    for s, sol in sols.items():
        series = []
        for t in steps:
            tot = 0.0
            for sid, o in sol["eval"]["per_site"].items():
                end = min(t, o["restore"])
                if end <= o["down"]:
                    continue
                cum = _site_cum_curves(incident_id, sid)
                tot += o["impact"] * sum(_cum_at(cum[k], end) - _cum_at(cum[k], o["down"])
                                         for k in ("revenue", "churn", "sla"))
            series.append(round(tot))
        timelines[s] = series

    base = results["optimized"]["total_impact_idr"]
    savings = {}
    for s in STRATEGIES:
        if s == "optimized":
            continue
        other = results[s]["total_impact_idr"]
        savings[s] = {
            "impact_saved_idr": other - base,
            "impact_saved_pct": round(100 * (other - base) / other, 1) if other else 0.0,
            "subscriber_hours_saved": results[s]["subscriber_hours"] - results["optimized"]["subscriber_hours"],
        }
    return {
        "incident_id": incident_id,
        "title": incident["title"],
        "now_clock": data.clock_str(incident, any_sol["now_h"]),
        "results": results,
        "savings_vs": savings,
        "timeline": {"hours": steps, "clock": [data.clock_str(incident, t) for t in steps], "series": timelines},
        "note": "Same incident, same teams, same travel and repair model; only the dispatch order differs. "
                "Impact counts from each site's outage start (incident detection or battery depletion).",
    }
