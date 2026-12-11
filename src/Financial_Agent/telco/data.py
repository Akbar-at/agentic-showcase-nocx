"""Data access and mutable incident state for the STEVIA telecom extension.

Static (synthetic) reference data lives in ``data/telco`` and is produced by
``scripts/generate_telco_dataset.py``. Mutable state per incident (simulation
clock, applied alarm injections, restored sites, remote actions and the
dispatched plan) lives in ``workspaces/telco/state`` so it can be reset at any
time without touching the reference data.

Time inside an incident is expressed in minutes (``*_min``) or hours (``*_h``)
since the incident was detected (t = 0).
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.getenv("TELCO_DATA_DIR", _PROJECT_ROOT / "data" / "telco"))
STATE_DIR = Path(os.getenv("TELCO_STATE_DIR", _PROJECT_ROOT / "workspaces" / "telco"))

_LOCK = threading.RLock()


# ---------------------------------------------------------------------------
# Static reference data
# ---------------------------------------------------------------------------

def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_road_matrix() -> dict[str, list[float]]:
    """Real road distances, {"lat,lon>lat,lon": [road_km, freeflow_min]}.

    Built by scripts/build_road_matrix.py (GraphHopper Matrix API). Empty when
    the file is missing or TELCO_ROAD_DISTANCES=0, and the engine then uses
    straight line x road_factor for every leg.
    """
    path = DATA_DIR / "road_matrix.json"
    if os.getenv("TELCO_ROAD_DISTANCES", "1") == "0" or not path.is_file():
        return {}
    return _read_json(path).get("pairs", {})


@lru_cache(maxsize=1)
def load_sites() -> dict[str, dict]:
    """All cell sites keyed by site_id."""
    return {s["site_id"]: s for s in _read_json(DATA_DIR / "sites.json")}


@lru_cache(maxsize=1)
def load_depots() -> dict[str, dict]:
    return {d["depot_id"]: d for d in _read_json(DATA_DIR / "depots.json")}


@lru_cache(maxsize=1)
def load_teams() -> dict[str, dict]:
    return {t["team_id"]: t for t in _read_json(DATA_DIR / "teams.json")}


@lru_cache(maxsize=1)
def load_fault_catalog() -> dict[str, dict]:
    return _read_json(DATA_DIR / "fault_catalog.json")


@lru_cache(maxsize=1)
def load_assumptions() -> dict[str, Any]:
    return _read_json(DATA_DIR / "assumptions.json")


def list_incident_ids() -> list[str]:
    return sorted(p.stem for p in (DATA_DIR / "incidents").glob("*.json"))


@lru_cache(maxsize=16)
def _load_incident_static(incident_id: str) -> dict:
    path = DATA_DIR / "incidents" / f"{incident_id}.json"
    if not path.is_file():
        raise KeyError(f"Unknown incident '{incident_id}'. Known: {', '.join(list_incident_ids())}")
    return _read_json(path)


def load_incident(incident_id: str) -> dict:
    """Return a deep copy of the static incident definition."""
    return json.loads(json.dumps(_load_incident_static(incident_id)))


def get_site(site_id: str) -> dict:
    sites = load_sites()
    if site_id not in sites:
        raise KeyError(f"Unknown site '{site_id}'")
    return sites[site_id]


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def detected_at(incident: dict) -> datetime:
    return datetime.fromisoformat(incident["detected_at"])


def clock_str(incident: dict, offset_h: float | None) -> str | None:
    """Wall-clock HH:MM for an offset in hours since detection."""
    if offset_h is None:
        return None
    return (detected_at(incident) + timedelta(hours=offset_h)).strftime("%H:%M")


def clock_hour(incident: dict, offset_h: float) -> float:
    """Fractional hour of day (0..24) at an offset in hours since detection."""
    t = detected_at(incident) + timedelta(hours=offset_h)
    return t.hour + t.minute / 60.0 + t.second / 3600.0


# ---------------------------------------------------------------------------
# Mutable incident state
# ---------------------------------------------------------------------------

def _state_path(incident_id: str) -> Path:
    return STATE_DIR / "state" / f"{incident_id}.json"


def _default_state(incident_id: str) -> dict:
    a = load_assumptions()
    return {
        "incident_id": incident_id,
        "clock_min": int(a.get("plan_delay_min", 10)),
        "applied_injections": [],
        "restored_sites": {},
        "remote_actions": {},
        "dispatch": None,
        "events": [],
    }


def get_state(incident_id: str) -> dict:
    load_incident(incident_id)  # validate id
    with _LOCK:
        path = _state_path(incident_id)
        if path.is_file():
            return _read_json(path)
        return _default_state(incident_id)


def save_state(state: dict) -> None:
    with _LOCK:
        path = _state_path(state["incident_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
        tmp.replace(path)


def reset_state(incident_id: str) -> dict:
    with _LOCK:
        state = _default_state(incident_id)
        save_state(state)
        plans_dir = STATE_DIR / "plans"
        if plans_dir.is_dir():
            for p in plans_dir.glob(f"{incident_id}*.json"):
                p.unlink()
        return state


def log_event(state: dict, kind: str, text: str) -> None:
    state.setdefault("events", []).append({"at_min": state.get("clock_min", 0), "kind": kind, "text": text})


def active_alarms(incident: dict, state: dict) -> list[dict]:
    """Alarms raised so far (base + applied injections), excluding restored sites."""
    alarms = list(incident["alarms"])
    for inj in incident.get("injections", []):
        if inj["injection_id"] in state.get("applied_injections", []):
            alarms.extend(inj["alarms"])
    restored = state.get("restored_sites", {})
    now = state.get("clock_min", 0)
    return [a for a in alarms if a["site_id"] not in restored and a.get("raised_min", 0) <= now]


def save_plan(plan: dict) -> Path:
    with _LOCK:
        plans_dir = STATE_DIR / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        path = plans_dir / f"{plan['incident_id']}.latest.json"
        path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
        return path


def load_latest_plan(incident_id: str) -> dict | None:
    path = STATE_DIR / "plans" / f"{incident_id}.latest.json"
    if path.is_file():
        return _read_json(path)
    return None


def briefs_dir() -> Path:
    path = STATE_DIR / "briefs"
    path.mkdir(parents=True, exist_ok=True)
    return path
