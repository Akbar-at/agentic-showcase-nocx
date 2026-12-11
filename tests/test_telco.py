"""Tests for the STEVIA telecom extension (no network, no API key needed).

Run from the project root:  python -m pytest tests/test_telco.py
"""

import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

# Isolate mutable state in a temp dir before importing the telco package.
_TMP = tempfile.mkdtemp(prefix="nocx-test-")
os.environ["TELCO_STATE_DIR"] = _TMP

from Financial_Agent.telco import data, engine, operations, rag  # noqa: E402

INCIDENTS = ["INC-JKT-001", "INC-JKT-002", "INC-SUM-001"]


@pytest.fixture(autouse=True)
def fresh_state():
    for inc in data.list_incident_ids():
        data.reset_state(inc)
    yield


def teardown_module(_):
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.mark.unit
def test_dataset_two_regions():
    sites = data.load_sites()
    regions = {s["region"] for s in sites.values()}
    assert regions == {"JKT", "SUM"}
    assert set(data.list_incident_ids()) == set(INCIDENTS)
    teams = data.load_teams()
    for inc_id in INCIDENTS:
        inc = data.load_incident(inc_id)
        for tid in inc["available_teams"]:
            assert teams[tid]["region"] == inc["region_code"]
        for a in inc["alarms"]:
            assert sites[a["site_id"]]["region"] == inc["region_code"]


@pytest.mark.unit
@pytest.mark.parametrize("inc_id", INCIDENTS)
def test_plan_is_complete_and_consistent(inc_id):
    plan = engine.plan_incident(inc_id, persist=False)
    teams = data.load_teams()
    assert plan["tasks"], "plan has tasks"
    ranks = [t["rank"] for t in plan["tasks"]]
    assert ranks == list(range(1, len(ranks) + 1))
    for t in plan["tasks"]:
        assert t["priority"] in ("P1", "P2", "P3", "P4")
        assert t["reasons"]
        if t["action"] == "DISPATCH":
            assert t["domain"] in teams[t["team_id"]]["capabilities"], "team must be capable"
            assert t["restore_h"] > t["arrival_h"] >= t["start_h"]
        if t["action"] == "BLOCKED":
            assert t["team_id"] is None


@pytest.mark.unit
def test_hub_root_cause_correlation():
    plan = engine.plan_incident("INC-JKT-001", persist=False)
    hub = next(t for t in plan["tasks"] if t["site_id"] == "JKT-KNG-001")
    assert set(hub["affected_sites"]) >= {"JKT-KNG-002", "JKT-KNG-003", "JKT-STB-001"}
    # Isolated sites are never dispatched on their own.
    assert not any(t["fault"] == "SITE_ISOLATED" for t in plan["tasks"])


@pytest.mark.unit
def test_remote_first_and_blocked():
    plan = engine.plan_incident("INC-JKT-002", persist=False)
    actions = {t["site_id"]: t["action"] for t in plan["tasks"]}
    assert actions["JKT-PIK-001"] == "REMOTE_RESET"
    assert actions["JKT-PLU-001"] == "BLOCKED"


@pytest.mark.unit
@pytest.mark.parametrize("inc_id", INCIDENTS)
def test_optimized_never_worse_than_baselines(inc_id):
    costs = {s: engine._solve(inc_id, s, None, None, None)["eval"]["weighted_cost"] for s in engine.STRATEGIES}
    for s in ("fifo", "nearest", "traffic_only"):
        assert costs["optimized"] <= costs[s] + 1e-6, (s, costs)


@pytest.mark.unit
def test_critical_site_is_p1_and_prioritized():
    plan = engine.plan_incident("INC-JKT-001", persist=False)
    hosp = next(t for t in plan["tasks"] if t["site_id"] == "JKT-RSP-001")
    assert hosp["priority"] == "P1"
    c = engine.compare_strategies("INC-JKT-001")
    assert c["results"]["optimized"]["critical_outage_h"] < c["results"]["traffic_only"]["critical_outage_h"]


@pytest.mark.unit
def test_region_travel_parameters_differ():
    jkt = engine.plan_incident("INC-JKT-001", persist=False)
    sm = engine.plan_incident("INC-SUM-001", persist=False)
    assert jkt["region_params"]["avg_speed_kmh"] != sm["region_params"]["avg_speed_kmh"]
    assert sm["summary"]["expected"]["km_driven"] > jkt["summary"]["expected"]["km_driven"]


@pytest.mark.unit
def test_replan_after_injection_and_dispatch_progress():
    inc = "INC-JKT-001"
    engine.plan_incident(inc)
    operations.commit_dispatch(inc)
    res = operations.inject_next(inc)
    assert res["ok"]
    operations.advance_clock(inc, 60)
    plan = engine.plan_incident(inc)
    sites = {t["site_id"] for t in plan["tasks"]}
    assert "JKT-SLM-001" in sites, "injected hospital alarm is planned"
    st = data.get_state(inc)
    assert st["restored_sites"], "finished field work restores sites"
    assert any(t["action"] == "IN_PROGRESS" for t in plan["tasks"]) or st["restored_sites"]


@pytest.mark.unit
def test_remote_reset_operation():
    r = operations.remote_reset("INC-JKT-001", "JKT-TBT-001")
    assert r["ok"]
    plan = engine.plan_incident("INC-JKT-001", persist=False)
    assert "JKT-TBT-001" not in {t["site_id"] for t in plan["tasks"]}
    assert not operations.remote_reset("INC-JKT-001", "JKT-KNG-001")["ok"]


@pytest.mark.unit
def test_rag_finds_relevant_sop():
    assert rag.search("genset before battery depletion")[0]["doc_id"] == "SOP-PWR-001"
    assert rag.search("fiber cut hub downstream isolated")[0]["doc_id"] == "SOP-TX-002"
    assert rag.search("landslide Berastagi road")[0]["doc_id"] == "GUIDE-FLD-005"
    assert rag.search("SOP-RAN-005")[0]["doc_id"] == "SOP-RAN-005"


@pytest.mark.tool
def test_agent_tools_registered_with_approval_gates():
    from Financial_Agent.tools import NATIVE_TOOLS, get_interrupt_config
    names = {t.name for t in NATIVE_TOOLS}
    for n in ("prioritize_incident_sites", "compare_dispatch_strategies", "search_noc_knowledge",
              "get_incident_status", "remote_reset_site", "dispatch_field_teams", "mark_site_restored"):
        assert n in names
    cfg = get_interrupt_config()
    for gated in ("remote_reset_site", "dispatch_field_teams", "mark_site_restored"):
        assert cfg[gated], f"{gated} must require approval"
    assert cfg["prioritize_incident_sites"] is False


@pytest.mark.tool
def test_prioritize_tool_output():
    from Financial_Agent.telco.agent_tools import prioritize_incident_sites, compare_dispatch_strategies
    out = prioritize_incident_sites.invoke({"incident_id": "INC-SUM-001"})
    assert "PLAN" in out and "| 1 |" in out
    out = compare_dispatch_strategies.invoke({"incident_id": "INC-SUM-001"})
    assert "Traffic-only" in out


@pytest.mark.mcp
def test_mcp_server_tools_direct():
    from Financial_Agent.mcp_servers.servers import telco_noc_server as srv
    inc = json.loads(srv.list_active_incidents())
    assert {i["region_code"] for i in inc} == {"JKT", "SUM"}
    alarms = json.loads(srv.get_incident_alarms("INC-SUM-001"))
    assert alarms["blocked_sites"][0]["site_id"] == "SUM-SBL-001"
    topo = json.loads(srv.get_hub_topology("SUM-PCB-001"))
    assert "SUM-BRS-001" in topo["downstream_sites"]


@pytest.mark.unit
def test_forecast_summary_flags_heavy_rain():
    from Financial_Agent.telco import context
    hourly = {"time": [f"2026-12-11T{h:02d}:00" for h in range(13, 19)],
              "precipitation": [0, 0.1, 0, 7.0, 0.9, 0.2], "precipitation_probability": [16, 39, 69, 90, 95, 90],
              "wind_gusts_10m": [13, 12, 18, 17, 17, 10], "temperature_2m": [33.6, 33.3, 31.2, 26.6, 26.6, 26.8],
              "weather_code": [1, 51, 3, 81, 61, 3]}
    s = context.summarize_forecast(hourly, 6)
    assert s["risk"] == "High" and s["peak_rain_at"] == "16:00" and s["peak_rain_mm_h"] == 7.0
    calm = context.summarize_forecast({**hourly, "precipitation": [0] * 6, "precipitation_probability": [5] * 6,
                                       "weather_code": [1] * 6}, 6)
    assert calm["risk"] == "Low"


@pytest.mark.unit
def test_google_news_rss_parsing():
    from Financial_Agent.telco import context
    xml = b"""<?xml version="1.0"?><rss><channel>
      <item><title>Listrik Medan padam - detikcom</title><link>https://example.org/a</link>
        <pubDate>Thu, 10 Dec 2026 15:19:00 GMT</pubDate><source url="https://detik.com">detikcom</source></item>
      <item><title>Banjir Medan</title><link>https://example.org/b</link><pubDate>bad date</pubDate></item>
    </channel></rss>"""
    items = context.parse_google_news_rss(xml, 5)
    assert items[0]["title"] == "Listrik Medan padam" and items[0]["source"] == "detikcom"
    assert len(items) == 2 and items[1]["published"] == "bad date"


@pytest.mark.mcp
def test_field_context_server_tools_registered():
    import asyncio
    from Financial_Agent.mcp_servers.servers import field_context_server as srv
    names = {t.name for t in asyncio.run(srv.mcp.list_tools())}
    assert names == {"get_incident_weather", "get_weather_forecast", "get_incident_news", "search_latest_news"}
    for inc in INCIDENTS:
        assert data.load_incident(inc).get("news_queries")


@pytest.mark.unit
@pytest.mark.parametrize("inc_id", INCIDENTS)
def test_monitor_saves_revenue_vs_baseline_when_all_restored(inc_id):
    from Financial_Agent.telco import monitor
    engine.plan_incident(inc_id)
    res = operations.commit_dispatch(inc_id)
    first = monitor.monitor(inc_id)
    assert first["totals"]["saving_projected_idr"] > 0
    assert first["telemetry"] and {"status", "traffic_gb_h", "normal_gb_h"} <= set(first["telemetry"][0])
    for _ in range(60):
        operations.advance_clock(inc_id, 15)
        engine.plan_incident(inc_id)
        m = monitor.monitor(inc_id)
        if all(r["state"] in ("restored", "blocked") for r in m["tasks"]):
            break
    t = m["totals"]
    assert all(r["state"] in ("restored", "blocked") for r in m["tasks"]), "incident runs to completion"
    assert t["saving_realized_idr"] > 0, "STEVIA beats baseline MTTR once every site is restored"
    assert t["avg_stevia_mttr_h"] < t["avg_baseline_mttr_h"]
    snap = data.get_state(inc_id)["comparison_at_dispatch"]
    assert snap["savings_vs"]["fifo"]["impact_saved_idr"] > 0, "frozen comparison keeps the decision's value"
    _ = res


def test_potential_impact():
    plan = engine.plan_incident("INC-JKT-001", persist=False)
    s = plan["summary"]
    pot = s["potential_impact_idr"]
    assert pot["horizon_h"] == engine.potential_horizon_h()
    assert pot["total"] == pot["revenue"] + pot["churn"] + pot["sla"]
    assert pot["total"] == pot["from_down_now"] + pot["from_at_risk"]
    # This incident has sites down now and sites still on battery inside the horizon.
    assert pot["from_down_now"] > 0 and pot["from_at_risk"] > 0
    assert s["at_risk_rate_idr_h"] > 0
    for t in plan["tasks"]:
        p = t["potential_impact_idr"]
        assert p["total"] >= 0
        # A battery site that outlasts the horizon has no potential impact yet.
        if t["battery_remaining_h"] is not None and t["battery_remaining_h"] >= pot["horizon_h"]:
            assert p["total"] == 0
