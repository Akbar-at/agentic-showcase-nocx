"""Real road geometry between two points (GraphHopper Routing API), for the map.

Only the drawing uses this; the engine's distances and travel times still come
from the straight line x road_factor model.

Each leg is cached on disk as one JSON file (the GraphHopper path), so a leg is
fetched once and then served instantly. The request body and cache key match
scripts/telco_route_geohash.py, so that script's cache can be copied in.

The free GraphHopper plan allows only ~15 requests per minute, so this module
never waits: when a call would come too soon, or after HTTP 429, it answers
"pending" with a retry_after and the caller asks again later.

Key: environment variable GRAPHHOPPER_API_KEY (e.g. in .env). Without it,
road_leg() answers "unavailable" and the map keeps straight lines.
Cache folder: ROAD_CACHE_DIR, default workspaces/telco/road_cache.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

import requests

GRAPHHOPPER_URL = "https://graphhopper.com/api/1/route"
MIN_SECONDS_BETWEEN_CALLS = 4.5
COOLDOWN_AFTER_429_S = 20.0

_ROOT = Path(__file__).resolve().parents[3]
_lock = threading.Lock()
_state = {"last_call": 0.0, "cooldown_until": 0.0}


def cache_dir() -> Path:
    d = Path(os.getenv("ROAD_CACHE_DIR") or _ROOT / "workspaces" / "telco" / "road_cache")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _body(a: tuple[float, float], b: tuple[float, float]) -> dict:
    return {
        "points": [[b_[1], b_[0]] for b_ in (a, b)],   # GraphHopper wants [lon, lat]
        "profile": "car",
        "points_encoded": False,
        "instructions": True,
        "calc_points": True,
        "details": ["street_name", "street_ref"],
        "locale": "en",
    }


def _key(body: dict) -> str:
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def _result(path: dict) -> dict:
    return {
        "source": "graphhopper",
        "coords": [[round(lat, 6), round(lon, 6)] for lon, lat, *_ in path["points"]["coordinates"]],
        "km": round(path["distance"] / 1000, 2),
        "min": round(path["time"] / 60000, 1),
    }


def road_leg(a: tuple[float, float], b: tuple[float, float]) -> dict:
    """Road geometry from a to b ((lat, lon) each).

    Returns {"source": "graphhopper", "coords": [[lat, lon], ...], "km", "min"},
    or {"source": "pending", "retry_after": s} when the rate limit says wait,
    or {"source": "unavailable" | "error", "detail": ...}.
    """
    body = _body(a, b)
    cached = cache_dir() / f"{_key(body)}.json"
    if cached.exists():
        return _result(json.loads(cached.read_text(encoding="utf-8")))

    api_key = os.getenv("GRAPHHOPPER_API_KEY")
    if not api_key:
        return {"source": "unavailable", "detail": "GRAPHHOPPER_API_KEY is not set"}

    with _lock:
        now = time.monotonic()
        wait = max(_state["cooldown_until"] - now,
                   _state["last_call"] + MIN_SECONDS_BETWEEN_CALLS - now)
        if wait > 0:
            return {"source": "pending", "retry_after": round(wait, 1)}
        _state["last_call"] = now

    try:
        resp = requests.post(GRAPHHOPPER_URL, params={"key": api_key}, json=body, timeout=30)
    except requests.RequestException as exc:
        return {"source": "error", "detail": str(exc)}
    if resp.status_code == 429:
        with _lock:
            _state["cooldown_until"] = time.monotonic() + COOLDOWN_AFTER_429_S
        return {"source": "pending", "retry_after": COOLDOWN_AFTER_429_S}
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code != 200 or "paths" not in data:
        return {"source": "error", "detail": f"GraphHopper {resp.status_code}: {data.get('message', '')}"}

    path = data["paths"][0]
    cached.write_text(json.dumps(path), encoding="utf-8")
    return _result(path)
