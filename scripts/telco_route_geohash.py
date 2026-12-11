"""Real-road routes and geohash corridors for the STEVIA synthetic incidents.

For every incident in data/telco/incidents/ the script routes from the depot
(FME office) of each available team to each alarmed site with the GraphHopper
Routing API, then:

  * builds a geohash corridor along each route (a point every 20 m, with a
    3x3 buffer grid ~20 m apart, encoded to geohash 6/7/8, tagged with the
    street name of that stretch),
  * compares the real road distance and drive time with the engine's model
    (straight line x road_factor / avg_speed_kmh from assumptions.json).

Sites listed in an incident's blocked_sites are skipped (they cannot be
reached). Responses are cached in <out>/cache/, so a re-run only calls the API
for legs it has not fetched yet.

Outputs in <out>/ (default: route_output_telco/):
  <INC>_legs.csv          one row per depot -> site leg: model vs GraphHopper
  <INC>_routes.geojson    the legs as LineStrings (for a map)
  <INC>_geohash{6,7,8}.csv distinct geohashes with road names, legs and sites
  <INC>_points.csv        every corridor point (only with --points; large)
  road_factor_summary.csv real road factor per region vs the assumed one

Usage (from the repository root):
  $env:GRAPHHOPPER_API_KEY="..."                       # PowerShell
  python scripts/telco_route_geohash.py                # all incidents
  python scripts/telco_route_geohash.py INC-JKT-001 --points
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "telco"
GRAPHHOPPER_URL = "https://graphhopper.com/api/1/route"
EARTH_RADIUS_M = 6_371_008.8
METRES_PER_DEG_LAT = 111_320.0
MIN_SECONDS_BETWEEN_CALLS = 4.5   # free plan allows only ~15 requests per minute


# ---------------------------------------------------------------------------
# Synthetic data
# ---------------------------------------------------------------------------
def load_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_dataset():
    sites = {s["site_id"]: s for s in load_json(DATA / "sites.json")}
    depots = {d["depot_id"]: d for d in load_json(DATA / "depots.json")}
    teams = {t["team_id"]: t for t in load_json(DATA / "teams.json")}
    assumptions = load_json(DATA / "assumptions.json")
    incidents = {
        p.stem: load_json(p) for p in sorted((DATA / "incidents").glob("*.json"))
    }
    return sites, depots, teams, assumptions, incidents


def region_params(assumptions: dict, region: str) -> tuple[float, float]:
    """(road_factor, avg_speed_kmh) for a region, as engine.region_params does."""
    r = assumptions.get("regions", {}).get(region, {})
    return (
        float(r.get("road_factor", assumptions["road_factor"])),
        float(r.get("avg_speed_kmh", assumptions["avg_speed_kmh"])),
    )


def incident_legs(incident: dict, sites: dict, depots: dict, teams: dict):
    """Depot -> site pairs for an incident: every depot of an available team
    to every alarmed, reachable site."""
    blocked = {b["site_id"] for b in incident.get("blocked_sites", [])}
    depot_ids = sorted({teams[t]["depot_id"] for t in incident["available_teams"]})
    site_ids = []
    for alarm in incident["alarms"]:
        sid = alarm["site_id"]
        if sid not in blocked and sid not in site_ids:
            site_ids.append(sid)
    teams_at = {
        d: sorted(t for t in incident["available_teams"] if teams[t]["depot_id"] == d)
        for d in depot_ids
    }
    legs = [(depots[d], sites[s], teams_at[d]) for d in depot_ids for s in site_ids]
    return legs, sorted(blocked)


# ---------------------------------------------------------------------------
# Geohash and geometry
# ---------------------------------------------------------------------------
_BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def geohash_encode(lat: float, lon: float, precision: int) -> str:
    lat_lo, lat_hi, lon_lo, lon_hi = -90.0, 90.0, -180.0, 180.0
    chars, bits, ch, even = [], 0, 0, True
    while len(chars) < precision:
        if even:
            mid = (lon_lo + lon_hi) / 2
            ch, lon_lo, lon_hi = ((ch << 1) | 1, mid, lon_hi) if lon >= mid else (ch << 1, lon_lo, mid)
        else:
            mid = (lat_lo + lat_hi) / 2
            ch, lat_lo, lat_hi = ((ch << 1) | 1, mid, lat_hi) if lat >= mid else (ch << 1, lat_lo, mid)
        even = not even
        bits += 1
        if bits == 5:
            chars.append(_BASE32[ch])
            bits, ch = 0, 0
    return "".join(chars)


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def street_name_per_vertex(path: dict, n: int) -> list[str]:
    """Name per vertex from the street_name / street_ref path details, then
    from the instructions' intervals for anything still unnamed."""
    names = [""] * n
    spans = []
    for key in ("street_name", "street_ref"):
        spans += path.get("details", {}).get(key, [])
    spans += [(*ins["interval"], ins.get("street_name")) for ins in path.get("instructions", [])]
    for start, end, value in spans:
        if value:
            for i in range(start, min(end, n - 1) + 1):
                if not names[i]:
                    names[i] = value
    return names


def densify(path: dict, step_m: float):
    """(lat, lon, street_name) every <= step_m metres, vertices included."""
    coords = [(lat, lon) for lon, lat, *_ in path["points"]["coordinates"]]
    names = street_name_per_vertex(path, len(coords))
    for idx in range(len(coords) - 1):
        (lat1, lon1), (lat2, lon2) = coords[idx], coords[idx + 1]
        yield lat1, lon1, names[idx]
        n_extra = int(haversine_m(lat1, lon1, lat2, lon2) // step_m)
        for k in range(1, n_extra + 1):
            t = k / (n_extra + 1)
            yield lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t, names[idx]
    if coords:
        yield (*coords[-1], names[-1])


def buffer_points(lat: float, lon: float, buffer_m: float, steps: int):
    dlat = buffer_m / METRES_PER_DEG_LAT
    dlon = buffer_m / (METRES_PER_DEG_LAT * math.cos(math.radians(lat)))
    for j in range(-steps, steps + 1):
        for k in range(-steps, steps + 1):
            yield lat + j * dlat, lon + k * dlon


# ---------------------------------------------------------------------------
# GraphHopper (cached)
# ---------------------------------------------------------------------------
class Router:
    def __init__(self, api_key: str, cache_dir: Path, profile: str = "car"):
        self.api_key = api_key
        self.profile = profile
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last_call = 0.0
        self.calls = 0

    def route(self, a: tuple[float, float], b: tuple[float, float]) -> dict:
        body = {
            "points": [[a[1], a[0]], [b[1], b[0]]],   # GraphHopper wants [lon, lat]
            "profile": self.profile,
            "points_encoded": False,
            "instructions": True,
            "calc_points": True,
            "details": ["street_name", "street_ref"],
            "locale": "en",
        }
        key = hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
        cached = self.cache_dir / f"{key}.json"
        if cached.exists():
            return load_json(cached)

        for attempt in range(6):
            wait = MIN_SECONDS_BETWEEN_CALLS - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            resp = requests.post(GRAPHHOPPER_URL, params={"key": self.api_key}, json=body, timeout=60)
            self.calls += 1
            if resp.status_code == 429:                      # per-minute limit: back off
                time.sleep(min(15 * (attempt + 1), 60))
                continue
            data = resp.json() if resp.content else {}
            if resp.status_code != 200 or "paths" not in data:
                raise RuntimeError(
                    f"GraphHopper error {resp.status_code}: {data.get('message', resp.text[:300])}"
                )
            path = data["paths"][0]
            cached.write_text(json.dumps(path), encoding="utf-8")
            return path
        raise RuntimeError("GraphHopper kept rate-limiting (HTTP 429); try again later.")


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
def process_incident(inc_id, incident, dataset, router, out: Path, step_m, buffer_m, buffer_steps, keep_points):
    sites, depots, teams, assumptions, _ = dataset
    region = incident.get("region_code") or next(iter(sites.values()))["region"]
    road_factor, speed = region_params(assumptions, region)
    legs, blocked = incident_legs(incident, sites, depots, teams)

    leg_rows, features, point_rows = [], [], []
    for n, (depot, site, team_ids) in enumerate(legs, 1):
        leg_id = f"{depot['depot_id']}>{site['site_id']}"
        print(f"  [{n}/{len(legs)}] {leg_id}", end="\r", flush=True)
        path = router.route((depot["lat"], depot["lon"]), (site["lat"], site["lon"]))

        straight_km = haversine_m(depot["lat"], depot["lon"], site["lat"], site["lon"]) / 1000
        gh_km = path["distance"] / 1000
        gh_min = path["time"] / 60000
        model_km = straight_km * road_factor
        leg_rows.append({
            "incident_id": inc_id,
            "leg_id": leg_id,
            "depot_id": depot["depot_id"],
            "depot_name": depot["name"],
            "teams": " ".join(team_ids),
            "site_id": site["site_id"],
            "site_name": site["name"],
            "straight_km": round(straight_km, 2),
            "model_road_km": round(model_km, 2),
            "model_travel_min": round(model_km / speed * 60, 1),
            "gh_road_km": round(gh_km, 2),
            "gh_drive_min_freeflow": round(gh_min, 1),
            "real_road_factor": round(gh_km / straight_km, 3) if straight_km > 0.05 else None,
            "gh_speed_kmh_freeflow": round(gh_km / (gh_min / 60), 1) if gh_min > 0 else None,
        })
        features.append({
            "type": "Feature",
            "properties": {k: leg_rows[-1][k] for k in
                           ("leg_id", "depot_id", "site_id", "teams", "gh_road_km", "gh_drive_min_freeflow")},
            "geometry": {"type": "LineString",
                         "coordinates": [c[:2] for c in path["points"]["coordinates"]]},
        })
        for lat, lon, name in densify(path, step_m):
            for blat, blon in buffer_points(lat, lon, buffer_m, buffer_steps):
                point_rows.append((leg_id, site["site_id"],
                                   geohash_encode(blat, blon, 6), geohash_encode(blat, blon, 7),
                                   geohash_encode(blat, blon, 8), blat, blon, name))
    print(" " * 60, end="\r")

    legs_df = pd.DataFrame(leg_rows)
    points = pd.DataFrame(point_rows, columns=["leg_id", "site_id", "geohash6", "geohash7",
                                               "geohash8", "latitude", "longitude", "road_name"])

    legs_df.to_csv(out / f"{inc_id}_legs.csv", index=False, encoding="utf-8-sig")
    (out / f"{inc_id}_routes.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    if keep_points:
        points.to_csv(out / f"{inc_id}_points.csv", index=False, encoding="utf-8-sig")

    join = lambda s: "; ".join(sorted({v for v in s if v}))  # noqa: E731
    for p in (6, 7, 8):
        col = f"geohash{p}"
        (points.groupby(col, sort=False)
               .agg(latitude=("latitude", "mean"), longitude=("longitude", "mean"),
                    road_names=("road_name", join), sites=("site_id", join),
                    n_legs=("leg_id", "nunique"))
               .reset_index()
               .to_csv(out / f"{inc_id}_geohash{p}.csv", index=False, encoding="utf-8-sig"))

    print(f"{inc_id} ({region}): {len(legs)} legs, {legs_df.gh_road_km.sum():,.0f} km of road, "
          f"{points.geohash7.nunique():,} gh7 / {points.geohash8.nunique():,} gh8"
          + (f"; skipped blocked: {', '.join(blocked)}" if blocked else ""))
    return legs_df.assign(region=region, assumed_road_factor=road_factor)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("incidents", nargs="*", help="incident ids (default: all)")
    ap.add_argument("--out", default="route_output_telco", help="output folder")
    ap.add_argument("--step", type=float, default=20.0, help="metres between corridor points")
    ap.add_argument("--buffer", type=float, default=20.0, help="metres between buffer grid points")
    ap.add_argument("--buffer-steps", type=int, default=1, help="grid half-width (1 = 3x3)")
    ap.add_argument("--points", action="store_true", help="also write every corridor point (large)")
    args = ap.parse_args()

    api_key = os.environ.get("GRAPHHOPPER_API_KEY")
    if not api_key:
        sys.exit("Set the GRAPHHOPPER_API_KEY environment variable first.")

    dataset = load_dataset()
    all_incidents = dataset[4]
    names = args.incidents or list(all_incidents)
    unknown = [n for n in names if n not in all_incidents]
    if unknown:
        sys.exit(f"Unknown incident(s): {', '.join(unknown)}. Known: {', '.join(all_incidents)}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    router = Router(api_key, out / "cache")

    frames = [process_incident(n, all_incidents[n], dataset, router, out,
                               args.step, args.buffer, args.buffer_steps, args.points)
              for n in names]

    legs = pd.concat(frames, ignore_index=True)
    summary = (legs.dropna(subset=["real_road_factor"])
                   .groupby("region")
                   .agg(legs=("leg_id", "count"),
                        assumed_road_factor=("assumed_road_factor", "first"),
                        real_road_factor_median=("real_road_factor", "median"),
                        real_road_factor_mean=("real_road_factor", "mean"),
                        model_km_total=("model_road_km", "sum"),
                        gh_km_total=("gh_road_km", "sum"))
                   .round(3).reset_index())
    summary.to_csv(out / "road_factor_summary.csv", index=False, encoding="utf-8-sig")
    print(f"\nGraphHopper calls this run: {router.calls} (rest from cache)")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
