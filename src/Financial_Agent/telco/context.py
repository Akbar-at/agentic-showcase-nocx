"""Live field context: weather forecast and latest-news grounding.

Two live, external sources give STEVIA situational awareness that the
network data alone cannot:

- Weather forecast: Open-Meteo (https://open-meteo.com), free, no API key.
  Hourly rain, rain probability, wind gusts and weather codes for the
  incident's impacted areas, summarised into field risk (flooding, slower
  travel, microwave links, landslides).
- Latest news: Google News search via its public RSS feed (no key; meant for
  personal, non-commercial use such as this lab), with Tavily news search as a
  fallback when Google rate-limits (needs TAVILY_API_KEY). Used to ground the
  incident in what is happening outside the network: PLN outages, floods,
  landslides, roadworks.

Results are cached for 15 minutes so a demo does not hammer either service.
The incident clock in the lab is simulated, but weather and news are real and
current ("now"), and are labelled that way.
"""

from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Any

from Financial_Agent.telco import data

CACHE_TTL_S = 900
HTTP_TIMEOUT_S = 12
USER_AGENT = "Mozilla/5.0 (compatible; STEVIA-lab/1.0)"
_cache: dict[str, tuple[float, Any]] = {}

WMO = {
    0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
    80: "Light showers", 81: "Showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm, hail",
    99: "Thunderstorm, heavy hail",
}


def _cached(key: str, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < CACHE_TTL_S:
        return hit[1]
    value = fn()
    _cache[key] = (now, value)
    return value


def _get(url: str, headers: dict | None = None, data_: bytes | None = None) -> bytes:
    req = urllib.request.Request(url, data=data_, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as resp:  # noqa: S310 (fixed https hosts)
        return resp.read()


# ---------------------------------------------------------------------------
# Weather
# ---------------------------------------------------------------------------

def summarize_forecast(hourly: dict, hours: int = 12) -> dict:
    """Turn an Open-Meteo hourly block into a field-risk summary."""
    times = hourly.get("time", [])[:hours]
    rain = [float(x or 0) for x in hourly.get("precipitation", [])[:hours]]
    prob = [int(x or 0) for x in hourly.get("precipitation_probability", [])[:hours]]
    gust = [float(x or 0) for x in hourly.get("wind_gusts_10m", [])[:hours]]
    codes = [int(x or 0) for x in hourly.get("weather_code", [])[:hours]]
    temp = [float(x or 0) for x in hourly.get("temperature_2m", [])[:hours]]
    if not times:
        return {"risk": "Unknown", "notes": ["No forecast data"]}
    peak_i = max(range(len(rain)), key=lambda i: rain[i]) if rain else 0
    max_rain, max_prob, max_gust = max(rain or [0]), max(prob or [0]), max(gust or [0])
    storm = any(c >= 95 for c in codes)
    total_rain = round(sum(rain), 1)
    if storm or max_rain >= 5 or total_rain >= 15:
        risk = "High"
    elif max_rain >= 2 or max_prob >= 70 or max_gust >= 45:
        risk = "Medium"
    else:
        risk = "Low"
    notes = []
    if max_rain >= 5 or storm:
        notes.append("Heavy rain or storm expected: plan for slower travel (about 12 km/h in Jakarta, GUIDE-FLD-004) and flooded access roads")
    elif max_rain >= 2 or max_prob >= 70:
        notes.append("Rain likely: allow extra travel time and check access before dispatch")
    if max_gust >= 45:
        notes.append("Strong gusts: risk of microwave antenna misalignment (SOP-TX-003)")
    if storm:
        notes.append("Thunderstorm: lightning safety for tower climbs; mains (PLN) trips more likely")
    if not notes:
        notes.append("No weather constraint on field work expected")
    return {
        "risk": risk,
        "window": f"{times[0][11:16]}–{times[-1][11:16]}",
        "now": {"time": times[0][11:16], "condition": WMO.get(codes[0], f"code {codes[0]}") if codes else "–",
                "code": codes[0] if codes else None,
                "temp_c": temp[0] if temp else None, "rain_mm_h": rain[0] if rain else None},
        # Worst WMO code in the window (higher codes are more severe): drives the "coming" icon.
        "worst_code": max(codes) if codes else None,
        "worst_condition": WMO.get(max(codes), f"code {max(codes)}") if codes else None,
        "peak_rain_mm_h": max_rain,
        "peak_rain_at": times[peak_i][11:16] if times else None,
        "total_rain_mm": total_rain,
        "max_rain_probability_pct": max_prob,
        "max_gust_kmh": max_gust,
        "thunderstorm": storm,
        "notes": notes,
        "hourly": [{"time": t[11:16], "rain_mm_h": r, "prob_pct": p, "gust_kmh": g, "condition": WMO.get(c, f"code {c}")}
                   for t, r, p, g, c in zip(times, rain, prob, gust, codes)],
    }


def forecast_points(points: list[dict], hours: int = 12) -> list[dict]:
    """Forecast for several named points in one Open-Meteo request."""
    hours = max(1, min(int(hours), 48))
    lats = ",".join(f"{p['lat']:.4f}" for p in points)
    lons = ",".join(f"{p['lon']:.4f}" for p in points)
    key = f"wx:{lats}:{lons}:{hours}"

    def fetch():
        url = ("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
            "latitude": lats, "longitude": lons, "forecast_hours": hours, "timezone": "Asia/Jakarta",
            "hourly": "precipitation,precipitation_probability,wind_gusts_10m,temperature_2m,weather_code",
        }))
        body = json.loads(_get(url))
        blocks = body if isinstance(body, list) else [body]
        return [{**p, **summarize_forecast(b.get("hourly", {}), hours)} for p, b in zip(points, blocks)]

    return _cached(key, fetch)


def incident_weather(incident_id: str, hours: int = 12, max_areas: int = 5) -> dict:
    """Live forecast for the incident's most impacted areas."""
    incident = data.load_incident(incident_id)
    state = data.get_state(incident_id)
    sites = data.load_sites()
    by_area: dict[str, dict] = {}
    for a in data.active_alarms(incident, state):
        s = sites[a["site_id"]]
        area = by_area.setdefault(s["area"], {"name": s["area"], "district": s["district"], "lat": 0.0, "lon": 0.0,
                                              "n": 0, "subscribers": 0})
        area["lat"] += s["lat"]; area["lon"] += s["lon"]; area["n"] += 1
        area["subscribers"] += s["subscribers"]
    areas = sorted(by_area.values(), key=lambda x: -x["subscribers"])[:max_areas]
    points = [{"name": a["name"], "district": a["district"], "lat": a["lat"] / a["n"], "lon": a["lon"] / a["n"]} for a in areas]
    try:
        results = forecast_points(points, hours)
    except Exception as exc:  # noqa: BLE001
        return {"incident_id": incident_id, "source": "Open-Meteo", "error": f"Weather service unavailable: {exc}", "areas": []}
    order = {"High": 0, "Medium": 1, "Low": 2, "Unknown": 3}
    worst = min((r["risk"] for r in results), key=lambda r: order.get(r, 3), default="Unknown")
    return {"incident_id": incident_id, "source": "Open-Meteo (live forecast, now)", "overall_risk": worst,
            "hours": hours, "areas": results}


# ---------------------------------------------------------------------------
# News grounding
# ---------------------------------------------------------------------------

def parse_google_news_rss(xml_bytes: bytes, max_results: int) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        source_el = item.find("source")
        source = source_el.text.strip() if source_el is not None and source_el.text else ""
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        if len(title) > 160:  # social posts come through as whole paragraphs
            title = title[:157].rsplit(" ", 1)[0] + "…"
        pub = item.findtext("pubDate") or ""
        try:
            published = parsedate_to_datetime(pub).astimezone().strftime("%Y-%m-%d %H:%M")
        except Exception:  # noqa: BLE001
            published = pub
        out.append({"title": title, "source": source, "published": published, "link": item.findtext("link") or ""})
        if len(out) >= max_results:
            break
    return out


def _google_news(query: str, max_results: int, language: str) -> list[dict]:
    params = {"q": f"{query} when:7d"}
    params.update({"hl": "id", "gl": "ID", "ceid": "ID:id"} if language == "id" else {"hl": "en-ID", "gl": "ID", "ceid": "ID:en"})
    return parse_google_news_rss(_get("https://news.google.com/rss/search?" + urllib.parse.urlencode(params)), max_results)


def _tavily_news(query: str, max_results: int) -> list[dict]:
    key = os.getenv("TAVILY_API_KEY", "")
    if not key:
        raise RuntimeError("TAVILY_API_KEY not set")
    body = json.dumps({"api_key": key, "query": query, "topic": "news", "days": 7, "max_results": max_results}).encode()
    res = json.loads(_get("https://api.tavily.com/search", {"Content-Type": "application/json"}, body))
    return [{"title": r.get("title", ""), "source": urllib.parse.urlparse(r.get("url", "")).netloc,
             "published": (r.get("published_date") or "")[:16], "link": r.get("url", "")} for r in res.get("results", [])]


def search_news(query: str, max_results: int = 6, language: str = "id") -> dict:
    """Latest news (last 7 days) for a query: Google News first, Tavily as fallback."""
    max_results = max(1, min(int(max_results), 10))
    key = f"news:{language}:{query}:{max_results}"

    def fetch():
        try:
            return {"query": query, "source": "Google News", "results": _google_news(query, max_results, language)}
        except Exception as g_exc:  # noqa: BLE001
            try:
                return {"query": query, "source": "Tavily news (fallback)", "results": _tavily_news(query, max_results),
                        "note": f"Google News unavailable ({g_exc})"}
            except Exception as t_exc:  # noqa: BLE001
                return {"query": query, "source": None, "results": [],
                        "error": f"News search unavailable: Google ({g_exc}); Tavily ({t_exc})"}

    result = _cached(key, fetch)
    if result.get("error"):
        _cache.pop(key, None)  # do not cache failures
    return result


def incident_news(incident_id: str, per_query: int = 4) -> dict:
    """Latest news for the incident's context queries (PLN outages, floods, landslides...)."""
    incident = data.load_incident(incident_id)
    queries = incident.get("news_queries") or [incident.get("region", "")]
    seen, items, sources, errors = set(), [], set(), []
    for q in queries:
        r = search_news(q, per_query)
        if r.get("source"):
            sources.add(r["source"])
        if r.get("error"):
            errors.append(r["error"])
        for it in r["results"]:
            if it["title"] in seen:
                continue
            seen.add(it["title"])
            items.append({**it, "query": q})
    items.sort(key=lambda x: x.get("published", ""), reverse=True)
    return {"incident_id": incident_id, "queries": queries, "sources": sorted(sources), "results": items[:12],
            "errors": errors[:2],
            "note": "Live news from the last 7 days. The lab incident itself is simulated; use the news as real-world context."}
