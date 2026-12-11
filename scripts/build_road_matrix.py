"""Fetch real road distances for the STEVIA incidents (GraphHopper Matrix API).

For each incident, the points are: the depots of its available teams, every
alarmed site and every site in its injections. The engine only ever drives
*to a site* (from a depot or from another site), so the matrix is fetched for
origins = all points, destinations = sites only, and the engine then uses the
road distance instead of straight line x road_factor (see engine.road_km).

Results are merged into data/telco/road_matrix.json after every block, so the
engine stays offline and deterministic and partial progress is never lost.

Cost on GraphHopper: about origins*destinations/2 credits (free plan: 500 a
day). The free plan allows at most 5 origins x 5 destinations per call, so the
matrix is fetched in 5x5 blocks. Depot -> site blocks go first (they set every
team's first leg). Blocks are only fetched while the credits left stay above
--reserve; run the script again the next day and it continues where it stopped
(each block's response is cached in workspaces/telco/matrix_cache).

Speed: all blocks are submitted to a thread pool at once (--workers, default:
one thread per block), behind one shared gate that paces calls by credits per
minute (--credits-per-min). The free plan's minute limit is the real ceiling:
on HTTP 429 every thread pauses together and the gate slows down, because
retrying through a 429 still costs credits.

Usage (from the repository root):
  $env:GRAPHHOPPER_API_KEY="..."
  python scripts/build_road_matrix.py                 # all incidents not yet complete
  python scripts/build_road_matrix.py INC-JKT-001 --force
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "telco"
OUT = DATA / "road_matrix.json"
CACHE = ROOT / "workspaces" / "telco" / "matrix_cache"   # per-block responses (gitignored)
BASE = "https://graphhopper.com/api/1"


def load(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def point_key(lat: float, lon: float) -> str:
    return f"{lat:.5f},{lon:.5f}"


def incident_points(incident: dict, sites: dict, depots: dict, teams: dict) -> list[tuple[str, float, float, bool]]:
    """(id, lat, lon, is_site) for the depots of the available teams, then sites."""
    ids: list[str] = []
    for t in incident["available_teams"]:
        d = teams[t]["depot_id"]
        if d not in ids:
            ids.append(d)
    alarms = list(incident["alarms"])
    for inj in incident.get("injections", []):
        alarms += inj.get("alarms", [])
    for a in alarms:
        if a["site_id"] not in ids:
            ids.append(a["site_id"])
    out = []
    for i in ids:
        if i in depots:
            out.append((i, depots[i]["lat"], depots[i]["lon"], False))
        else:
            out.append((i, sites[i]["lat"], sites[i]["lon"], True))
    return out


def credits_left(api_key: str) -> int | None:
    """Credits left today, read from the rate-limit header of an info call."""
    r = requests.get(f"{BASE}/info", params={"key": api_key}, timeout=30)
    v = r.headers.get("X-RateLimit-Remaining")
    return int(v) if v is not None else None


def _chunks(seq, n):
    return [seq[i:i + n] for i in range(0, len(seq), n)]


def _cost(fr, to) -> int:
    return len(fr) * len(to) // 2 or 1


def plan_blocks(points, block: int) -> list[tuple[list[int], list[int]]]:
    """origin x destination blocks: depots first, destinations are sites only."""
    depots = [i for i, p in enumerate(points) if not p[3]]
    sites = [i for i, p in enumerate(points) if p[3]]
    to_chunks = _chunks(sites, block)
    return [(fr, to) for fr in _chunks(depots, block) + _chunks(sites, block) for to in to_chunks]


def _body(points, fr, to) -> dict:
    return {
        "from_points": [[points[i][2], points[i][1]] for i in fr],   # [lon, lat]
        "to_points": [[points[j][2], points[j][1]] for j in to],
        "profile": "car",
        "out_arrays": ["distances", "times"],
        "fail_fast": False,
    }


def seed_from_route_cache(points, pairs: dict) -> int:
    """Copy pairs already routed one by one (scripts/telco_route_geohash.py and
    the console's /api/road-leg, cached in workspaces/telco/road_cache) into the
    matrix, so the Matrix API is only asked for what is still missing."""
    sys.path.insert(0, str(ROOT / "src"))
    from Financial_Agent.telco import roads   # same request body and cache key

    n = 0
    for a in points:
        for b in points:
            if a is b or not b[3]:
                continue
            key = f"{point_key(a[1], a[2])}>{point_key(b[1], b[2])}"
            if key in pairs:
                continue
            f = roads.cache_dir() / f"{roads._key(roads._body((a[1], a[2]), (b[1], b[2])))}.json"
            if f.is_file():
                path = load(f)
                pairs[key] = [round(path["distance"] / 1000, 3), round(path["time"] / 60000, 1)]
                n += 1
    return n


def _cache_path(body: dict) -> Path:
    return CACHE / (hashlib.sha1(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16] + ".json")


class _Gate:
    """One pacing gate shared by all threads: each call books its credits on a
    credits-per-minute budget; a 429 pauses everyone and halves the rate."""

    def __init__(self, credits_per_min: float):
        self.rate = credits_per_min / 60.0          # credits a second
        self.lock = threading.Lock()
        self.next_at = time.monotonic()

    def wait(self, cost: int) -> None:
        with self.lock:
            start = max(time.monotonic(), self.next_at)
            self.next_at = start + cost / self.rate
        time.sleep(max(0.0, start - time.monotonic()))

    def throttled(self) -> None:
        with self.lock:
            self.rate = max(self.rate / 2, 1 / 60)
            self.next_at = max(self.next_at, time.monotonic() + 60.0)


def _fetch_block(body: dict, cost: int, api_key: str, gate: _Gate) -> dict:
    path = _cache_path(body)
    if path.is_file():
        return load(path)
    for _ in range(6):
        gate.wait(cost)
        r = requests.post(f"{BASE}/matrix", params={"key": api_key}, json=body, timeout=120)
        if r.status_code == 429:
            gate.throttled()
            continue
        break
    data = r.json() if r.content else {}
    if r.status_code != 200 or "distances" not in data:
        raise RuntimeError(f"GraphHopper Matrix error {r.status_code}: {data.get('message', r.text[:300])}")
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("incidents", nargs="*", help="incident ids (default: all)")
    ap.add_argument("--force", action="store_true", help="refetch incidents already complete (cache still used)")
    ap.add_argument("--reserve", type=int, default=10, help="credits to keep for other use")
    ap.add_argument("--block", type=int, default=5, help="max origins/destinations per call (free plan: 5)")
    ap.add_argument("--workers", type=int, default=0, help="threads (default 0 = one per block)")
    ap.add_argument("--credits-per-min", type=float, default=15.0,
                    help="pace of the shared gate (free plan: ~15 credits a minute)")
    args = ap.parse_args()

    api_key = os.environ.get("GRAPHHOPPER_API_KEY")
    if not api_key:
        sys.exit("Set the GRAPHHOPPER_API_KEY environment variable first.")

    sites = {s["site_id"]: s for s in load(DATA / "sites.json")}
    depots = {d["depot_id"]: d for d in load(DATA / "depots.json")}
    teams = {t["team_id"]: t for t in load(DATA / "teams.json")}
    incidents = {p.stem: load(p) for p in sorted((DATA / "incidents").glob("*.json"))}

    matrix = load(OUT) if OUT.exists() else {
        "source": "GraphHopper Matrix API, profile car (OpenStreetMap data)",
        "note": "Road distance per ordered pair of points (destinations are sites), key "
                "'lat,lon>lat,lon' (5 decimals). Value [road_km, freeflow_min]. "
                "Built by scripts/build_road_matrix.py.",
        "incidents": {},
        "pairs": {},
    }

    def save():
        OUT.write_text(json.dumps(matrix, indent=1), encoding="utf-8")

    names = args.incidents or list(incidents)
    for inc_id in names:
        if inc_id not in incidents:
            sys.exit(f"Unknown incident {inc_id}. Known: {', '.join(incidents)}")
        prev = matrix["incidents"].get(inc_id)
        if prev and prev.get("complete") and not args.force:
            print(f"{inc_id}: complete in {OUT.name}, skipped (use --force to refetch)")
            continue
        points = incident_points(incidents[inc_id], sites, depots, teams)
        seeded = seed_from_route_cache(points, matrix["pairs"])
        save()
        print(f"{inc_id}: {seeded} pairs reused from earlier route fetches (no API call)")

        def missing(fr, to):
            return any(i != j and f"{point_key(points[i][1], points[i][2])}>"
                       f"{point_key(points[j][1], points[j][2])}" not in matrix["pairs"]
                       for i in fr for j in to)

        all_blocks = plan_blocks(points, args.block)
        blocks = [(fr, to) for fr, to in all_blocks if missing(fr, to)]

        # Cached blocks are free; pick uncached blocks in order while credits allow.
        left = credits_left(api_key)
        budget = (left if left is not None else 10**9) - args.reserve
        todo, skipped, need = [], 0, 0
        for fr, to in blocks:
            body, cost = _body(points, fr, to), _cost(fr, to)
            if _cache_path(body).is_file():
                todo.append((fr, to, body, cost))
            elif need + cost <= budget:
                need += cost
                todo.append((fr, to, body, cost))
            else:
                skipped += 1
        print(f"{inc_id}: {len(points)} points, {len(blocks)} blocks, ~{need} credits now "
              f"({left} left), {skipped} blocks left for the next run")

        info = matrix["incidents"].setdefault(inc_id, {})
        info.update(points=[p[0] for p in points], blocks_total=len(blocks))
        done_blocks, failed = 0, 0
        gate = _Gate(args.credits_per_min)
        workers = args.workers or max(1, len(todo))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_fetch_block, body, cost, api_key, gate): (fr, to)
                       for fr, to, body, cost in todo}
            for fut in as_completed(futures):
                fr, to = futures[fut]
                try:
                    data = fut.result()
                except Exception as exc:  # keep the blocks that did succeed
                    failed += 1
                    print(f"\n  block failed: {exc}")
                    continue
                for a, i in enumerate(fr):
                    for b, j in enumerate(to):
                        d, t = data["distances"][a][b], data["times"][a][b]
                        if i == j or d is None:
                            continue
                        matrix["pairs"][f"{point_key(points[i][1], points[i][2])}>"
                                        f"{point_key(points[j][1], points[j][2])}"] = [
                            round(d / 1000, 3), round(t / 60, 1)]
                done_blocks += 1
                info.update(blocks_done=done_blocks, fetched=date.today().isoformat())
                save()
                print(f"  block {done_blocks}/{len(blocks)}", end="\r", flush=True)
        info["complete"] = done_blocks == len(blocks)
        save()
        state = "complete" if info["complete"] else f"partial ({done_blocks}/{len(blocks)} blocks; run again later)"
        print(f"{inc_id}: {state}" + (f", {failed} blocks failed" if failed else ""))

    done = ", ".join(k for k, v in matrix["incidents"].items() if v.get("complete")) or "none"
    print(f"{OUT.relative_to(ROOT)}: {len(matrix['pairs'])} pairs; incidents complete: {done}")


if __name__ == "__main__":
    main()
