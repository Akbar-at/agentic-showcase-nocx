# STEVIA — 8-minute presentation outline

STEVIA (Smart Telecom Event & Value Impact Agent) · Group NOCX · Option 4 · Revenue-at-Risk Incident Prioritization & Dispatch Agent

Pillars (MECE): 1. Triage · 2. Impact · 3. Dispatch · 4. Prove & adapt — business value is the outcome of all four.

| Time | Slide / demo | Key message | Speaker |
|---|---|---|---|
| 0:00–0:45 | **Problem** | Multi-site incident = more broken sites than field teams. Today the order is FIFO / nearest / "highest traffic" by gut feel. Every hour a high-value site is down costs revenue, SLA penalties and pushes subscribers to churn. | |
| 0:45–1:30 | **Solution** | Trigger: incident → Output: prioritized site fix list + team routes on a map. Priority = business impact (revenue, churn, SLA, critical sites) × distance. Bottom line: faster response, revenue protection, churn prevention. | |
| 1:30–2:30 | **Architecture** (one diagram) | Baseline DeepAgents app + 4 telecom Skills + 7 native tools + MCP server (simulated OSS/NMS) + RAG (SOPs/policy) + deterministic engine + console. LLM orchestrates and explains; engine ranks (reproducible); humans approve actions. | |
| 2:30–5:30 | **Live demo** (console) | 1) INC-JKT-001 map & KPIs → 2) Agent "Triage & prioritize": tool cards, approve reset + dispatch → 3) Bottom line tab → 4) New alarm: hospital on battery → re-plan → 5) Switch to North Sumatra: long distances, landslide block, Karo hub. | |
| 5:30–6:30 | **Results** | JKT-001: −22% impact vs FIFO, hospital outage 2.1 h vs 6.2 h. SUM-001: −21% vs traffic-only, 214 km less driving, critical outage 3.0 h vs 9.1 h. JKT-002: −20% vs traffic-only. | |
| 6:30–7:15 | **Why it is agentic** | Skills decide the workflow; MCP = network data; RAG = SOP grounding with citations; tools = math; human-in-the-loop for network actions; re-plans when the world changes. | |
| 7:15–8:00 | **Limits & next steps + individual showcase** | Synthetic data, straight-line travel, BM25 RAG. Next: real OSS/NMS + inventory + BSS revenue feeds, live traffic/road data, BGE reranker RAG, multi-agent (triage / dispatch / customer-comms). | |

## Backup answers
- **Why not let the LLM rank?** Rankings must be reproducible and auditable; the LLM explains and acts, the engine computes.
- **Is traffic = revenue?** No — we use traffic at that hour minus what neighbours absorb, plus churn (repeat failures) and enterprise SLA, plus a policy penalty for critical sites.
- **How does distance enter?** Each team's route is optimized on impact restored per hour of travel + repair; the P-scale includes a field-efficiency score.
- **What if a team is already on site?** Re-planning locks in-progress jobs and re-optimizes the rest.
- **Data?** Synthetic Jakarta + North Sumatra network, documented assumptions (`data/telco/assumptions.json`).
