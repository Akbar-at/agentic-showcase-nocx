# STEVIA — Smart Telecom Event & Value Impact Agent

**Group NOCX · Option 4 · PLA project:** Revenue-at-Risk Incident Prioritization & Dispatch Agent —
Financial Agent baseline extended into telecom with **Skills + Tools + RAG + MCP** and a **map console**.

**Objective:** minimise revenue loss and churn exposure during network incidents by restoring the most
business value per hour — the right field team, to the right site, in the right order.

| Pillar | Question it answers | What STEVIA does |
|---|---|---|
| **1. Triage** | What is really broken? | Correlates alarms to root causes (a hub fault isolates downstream sites), separates sites down from sites at risk (battery), flags remote-fixable faults |
| **2. Impact** | What does each outage cost per hour? | Revenue at risk (traffic at that hour minus neighbour coverage), enterprise SLA exposure, churn exposure (repeat failures), critical-service obligations |
| **3. Dispatch** | Who goes where, in what order? | Team capability, distance-aware routes (travel time and km), remote reset first, blocked/unsafe access, human approval before acting |
| **4. Prove & adapt** | Did it work, and what changed? | Re-plans on new alarms / restored sites; measures revenue protected, churn avoided and time saved vs FIFO, nearest-first and traffic-only |

**Bottom line:** faster response to failure · revenue protection · churn prevention.

All data is **synthetic** (two regions: **Jakarta** and **North Sumatra**).

---

## 1. What it does

| Step | Who | What |
|---|---|---|
| Trigger | Incident (alarms) | Fiber cut, PLN power failure, RAN faults, new alarms arriving mid-incident |
| Triage | Agent + MCP (simulated OSS/NMS) | Correlates root causes: a hub fault isolates its downstream sites; battery-backed sites near depletion; remote-fixable faults; blocked access |
| Ground | Agent + RAG | Retrieves SOPs / policy / field guides and cites them (POL-PRI-001, SOP-PWR-001, GUIDE-FLD-005 ...) |
| Rank & route | Deterministic engine (tool) | Business impact per outage hour × distance-aware routing per team → P1–P4 fix list with ETAs |
| Prove | Engine (tool) | Same incident simulated with FIFO, nearest-first, traffic-only → IDR saved, subscriber-hours saved, critical outage hours |
| Act | Agent + human approval | Remote reset and field dispatch pause for **Approve / Reject** |
| Output | Console + brief | Guided steps (alarm → ticket → fix list → dispatch → monitor → outcome) on a filterable map, agent brief and work orders |
| Re-plan | Agent / console | New alarm, restored site, clock advance → teams on site stay locked, the rest is re-optimized |

### Priority scale (distance-aware)
- **Impact score** — revenue at risk + churn exposure + SLA exposure (+ critical-site policy penalty) per outage hour, at that time of day.
- **Field-efficiency score** — impact restored per hour of **travel + repair** from the team's previous stop (this is where distance enters).
- **Priority score** = 60% impact + 40% efficiency, discounted for sites still on battery → **P1** (act now), **P2**, **P3**, **P4**.
- Critical sites (hospital, airport, government) that are down or < 1 h battery are always P1.
- Fix order = planned start across teams; each team route is optimized (greedy value-per-hour + local search, multi-start), so it is never worse than FIFO / nearest / traffic-only on the objective.

### Results on the scripted incidents (deterministic)
| Incident | vs traffic-only | vs FIFO | Critical-site outage |
|---|---|---|---|
| INC-JKT-001 South Jakarta PLN + Kuningan fiber cut | −7.7% impact (IDR 9.8M) | −22.1% (IDR 33.4M) | 2.1 h vs 6.2 h |
| INC-JKT-002 North Jakarta flood | −20.4% (IDR 23.9M) | −7.7% (IDR 7.8M) | — (no critical site) |
| INC-SUM-001 North Sumatra storm + landslide | −21.0% (IDR 19.6M), 214 km less driving | −13.2% (IDR 11.1M) | 3.0 h vs 9.1 h |

Plan computed at T+15 min, default weights. Numbers change when the clock moves, alarms are injected or weights
are tuned — the console always shows the live comparison.

---

## 2. What was added to the baseline

```
data/telco/                          synthetic dataset (generated) + RAG knowledge base
  sites.json depots.json teams.json  98 sites (64 Jakarta, 34 North Sumatra), 7 depots, 9 teams
  fault_catalog.json assumptions.json
  incidents/INC-*.json               3 incidents with alarms + scripted "new alarm" injections
  knowledge/*.md                     11 SOPs / policies / field guides (RAG corpus)
scripts/generate_telco_dataset.py    regenerates the dataset (fixed seed)
src/Financial_Agent/telco/
  data.py                            data access + per-incident state (clock, restored, dispatch)
  engine.py                          correlation, impact model, routing optimizer, priority scale, comparison
  rag.py                             BM25 retrieval over the knowledge base (no model download)
  operations.py                      dispatch / remote reset / restore / inject / clock
  agent_tools.py                     7 native @tool functions (auto-registered via tools.py)
src/Financial_Agent/mcp_servers/servers/telco_noc_server.py   MCP server "telco_noc" (simulated OSS/NMS)
skills/incident-site-prioritization/  main playbook
skills/incident-triage/               alarm correlation
skills/field-dispatch-brief/          per-team work orders + dispatch
skills/incident-bottom-line-report/   management report
console/                              FastAPI + Leaflet + Chart.js web console (libraries vendored)
tests/test_telco.py                   17 tests, offline
```

Baseline files touched (small, additive): `tools/tools.py` (import the telco tools), `tools/registry.py`
(approval gates), `mcp_servers/mcp.py` (register `telco_noc`), `.env` (agent identity), `pyproject.toml`.
The finance skills, Yahoo Finance MCP server and subagents still work.

### Agent capabilities map
| Capability | Implementation |
|---|---|
| **Skills** | 4 telecom skills (SKILL.md playbooks the agent loads on demand) |
| **Native tools** | `prioritize_incident_sites`, `compare_dispatch_strategies`, `search_noc_knowledge`, `get_incident_status`, `remote_reset_site`*, `dispatch_field_teams`*, `mark_site_restored`* (*approval required) |
| **MCP** | `telco_noc_list_active_incidents`, `_get_incident_alarms`, `_get_site_info`, `_get_site_kpis`, `_get_hub_topology`, resource `noc://network-summary` |
| **RAG** | `search_noc_knowledge` over `data/telco/knowledge` (BM25, chunked by section, doc-id boost, cited answers) |
| **Human-in-the-loop** | DeepAgents `interrupt_on` → CLI prompt or console Approve/Reject card |
| **Memory/workspace** | Brief and work orders written to `/workspace/telco/...` and shown in the console |

---

## 3. Setup

Python 3.11+ (tested on 3.12). Use a venv (no conda needed).

**Linux / macOS**
```bash
cd NOCX
python3 -m venv .venv
source .venv/bin/activate
pip install -r financial-agent-constraints.txt
pip install -e . --no-deps
pip install fastapi "uvicorn[standard]" pytest
cp .env.example .env        # then put your TokenHub key in TOKENHUB_API_KEY
```

**Windows (PowerShell)**
```powershell
cd NOCX
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r financial-agent-constraints.txt
pip install -e . --no-deps
pip install fastapi "uvicorn[standard]" pytest
copy .env.example .env      # then put your TokenHub key in TOKENHUB_API_KEY
```
(With uv: `uv sync` then `uv pip install fastapi "uvicorn[standard]"`.)

Optional: regenerate the dataset with `python scripts/generate_telco_dataset.py`.

---

## 4. Run

**Console (recommended for the demo)**
```bash
./run_console.sh            # Windows: run_console.bat
# open http://127.0.0.1:8800
```
The map tiles (OpenStreetMap) need internet; everything else is local. The agent chat needs the TokenHub key.

**CLI (baseline style)**
```bash
python main.py -c noc -r "Incident INC-JKT-001 just happened. Triage it and give me the prioritized site fix list with routes and the bottom line."
python main.py -i -c noc     # interactive; approvals are asked in the terminal
```

**Tests (offline, ~7 s)**
```bash
python -m pytest tests/test_telco.py
```

---

## 5. Demo script (≈ 4 minutes of the 8)

The console is a guided story — one step at a time, each with its own map state.

1. **Alarm** — a "New incident detected" notification pops up; open the alarm console and the 17 raw alarms stream in.
2. **Ticket** — the alarms collapse into one ticket: root causes (Kuningan hub isolates 3 sites), **subscribers impacted** (77,674 now + 17,687 at risk on battery), **HVC / MVC / LVC** split, IDR per hour, impacted sites.
3. **Prioritize** — P1–P4 fix list with **traffic per site**, subscribers and HVC count; click "Only P1" to focus, click a row for the reasons.
4. **Dispatch** — FME offices appear with team routes; filter by team in the legend; approve the dispatch (or let STEVIA do it via Ask STEVIA).
5. **Monitor** — inject the new alarm (RSCM hospital on battery) and advance the clock: the hospital becomes P1, teams on site keep working, finished sites turn green.
6. **Outcome** — three numbers: faster response, revenue protected, subscriber-hours avoided versus naive dispatch.

Switch to **North Sumatra** in the header for the long-distance version (Medan, Siantar, Lake Toba, landslide-blocked Sibolangit).

## 6. Assumptions and limits (say these out loud)
- Synthetic data; IDR values are planning assumptions (revenue per GB, ARPU, churn probability, SLA penalty) listed in `data/telco/assumptions.json` and the console *Tune* tab.
- Travel = straight-line distance × road factor ÷ regional average speed (Jakarta 22 km/h, North Sumatra 38 km/h); no live traffic.
- The LLM never computes the ranking — it orchestrates tools, explains and asks for approval. Rankings are reproducible.
- RAG is BM25 (lexical); it can be swapped for the BGE embedding + reranker from the minimal-agent project.
- Production path: replace the MCP server's data with real OSS/NMS/inventory/BSS feeds; the agent, skills and tools stay the same.
