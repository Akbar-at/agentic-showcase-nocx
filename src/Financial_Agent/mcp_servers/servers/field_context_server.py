"""Field Context MCP server - live weather forecast and latest-news grounding.

Gives STEVIA situational awareness beyond the network data:

- Weather forecast from Open-Meteo (live, free, no API key): rain, storms and
  wind for the incident's impacted areas, summarised as field risk.
- Latest news via Google News search (RSS), with Tavily news search as a
  fallback: PLN outages, floods, landslides and roadworks in the incident area.

Tools are read-only. Tool names are exposed as "field_context_<tool>".
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[3]
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[4] / ".env")
except Exception:  # noqa: BLE001
    pass

from mcp.server.fastmcp import FastMCP  # noqa: E402

from Financial_Agent.telco import context  # noqa: E402

mcp = FastMCP("Field Context Server")


def _j(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False)


@mcp.tool()
def get_incident_weather(incident_id: str, hours: int = 12) -> str:
    """Live weather forecast for an incident's most impacted areas: rain, storms, wind and the resulting field risk (High / Medium / Low) with dispatch notes.

    Args:
        incident_id: Incident id, e.g. INC-JKT-001.
        hours: Forecast window in hours from now (1-48, default 12).
    """
    w = context.incident_weather(incident_id, hours)
    for a in w.get("areas", []):
        a.pop("hourly", None)  # keep the agent's context small
    return _j(w)


@mcp.tool()
def get_weather_forecast(latitude: float, longitude: float, hours: int = 12, place: str = "") -> str:
    """Live hourly weather forecast for any coordinate, summarised as field risk.

    Args:
        latitude: Latitude in degrees.
        longitude: Longitude in degrees.
        hours: Forecast window in hours from now (1-48, default 12).
        place: Optional place name for the label.
    """
    try:
        r = context.forecast_points([{"name": place or f"{latitude:.3f},{longitude:.3f}", "lat": latitude, "lon": longitude}], hours)
        return _j({"source": "Open-Meteo (live forecast, now)", **r[0]})
    except Exception as exc:  # noqa: BLE001
        return _j({"error": f"Weather service unavailable: {exc}"})


@mcp.tool()
def get_incident_news(incident_id: str) -> str:
    """Latest news (last 7 days) relevant to an incident's area: PLN outages, floods, landslides, network disruption. Cite source and date.

    Args:
        incident_id: Incident id, e.g. INC-SUM-001.
    """
    return _j(context.incident_news(incident_id))


@mcp.tool()
def search_latest_news(query: str, max_results: int = 6, language: str = "id") -> str:
    """Search the latest news (last 7 days) via Google News, with Tavily as a fallback. Cite source and date.

    Args:
        query: What to search for, e.g. "pemadaman listrik PLN Medan".
        max_results: Number of articles (1-10, default 6).
        language: "id" for Indonesian sources (default) or "en".
    """
    return _j(context.search_news(query, max_results, language))


@mcp.prompt()
def instruction_manual() -> str:
    """How to use the Field Context server."""
    return (
        "Field Context Server: live weather and news for situational awareness. "
        "Use get_incident_weather to see whether rain, storms or wind will slow travel or threaten field safety, "
        "and get_incident_news to ground the incident in real events (PLN outages, floods, landslides). "
        "Weather and news are real and current; the lab incident itself is simulated, so present them as context. "
        "Always cite the news source and date."
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
