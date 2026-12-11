"""STEVIA console - web UI for incident site-fix prioritization.

Run from the project root (with the venv active):

    uvicorn console.server:app --host 127.0.0.1 --port 8800

Then open http://127.0.0.1:8800

The console shows the incident on a map with the priority scale and team
routes, the ranked fix list, the bottom-line comparison and the agent's brief.
It also hosts a chat with the same DeepAgents agent used by the CLI; tool
calls that need approval (remote reset, dispatch, restore) appear as
Approve / Reject cards.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from Financial_Agent.telco import data, engine, operations, rag  # noqa: E402

logger = logging.getLogger("stevia.console")
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="STEVIA Console")

# Optional HTTP Basic login for the whole console (pages, API and SSE).
# Enabled when CONSOLE_USER and CONSOLE_PASSWORD are set (e.g. in .env);
# required whenever the console is exposed beyond localhost.
_USER = os.getenv("CONSOLE_USER", "")
_PASS = os.getenv("CONSOLE_PASSWORD", "")


@app.middleware("http")
async def basic_auth(request, call_next):
    if not (_USER and _PASS) or request.url.path == "/api/health":
        return await call_next(request)
    import base64
    import secrets
    from fastapi.responses import Response

    header = request.headers.get("authorization", "")
    if header.lower().startswith("basic "):
        try:
            user, _, pwd = base64.b64decode(header[6:]).decode("utf-8").partition(":")
            if secrets.compare_digest(user, _USER) and secrets.compare_digest(pwd, _PASS):
                return await call_next(request)
        except Exception:  # noqa: BLE001
            pass
    return Response("Login required", status_code=401,
                    headers={"WWW-Authenticate": 'Basic realm="STEVIA Console"'})


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/arch")
def architecture() -> FileResponse:
    return FileResponse(STATIC / "arch.html")


@app.get("/arch/detail")
def architecture_detail() -> FileResponse:
    return FileResponse(STATIC / "arch-detail.html")


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

@app.get("/api/network")
def network() -> dict:
    return {
        "sites": list(data.load_sites().values()),
        "depots": list(data.load_depots().values()),
        "teams": list(data.load_teams().values()),
        "assumptions": {k: v for k, v in data.load_assumptions().items() if k != "traffic_profiles"},
        "knowledge": rag.list_documents(),
    }


@app.get("/api/incidents")
def incidents() -> list[dict]:
    out = []
    for inc_id in data.list_incident_ids():
        inc = data.load_incident(inc_id)
        out.append({"incident_id": inc_id, "title": inc["title"], "region": inc["region"],
                    "region_code": inc.get("region_code", "JKT"),
                    "detected_at": inc["detected_at"], "available_teams": inc["available_teams"],
                    "description": inc["description"]})
    return out


def _incident_view(incident_id: str) -> dict:
    inc = data.load_incident(incident_id)
    st = data.get_state(incident_id)
    catalog = data.load_fault_catalog()
    alarms = []
    for a in data.active_alarms(inc, st):
        alarms.append({**a, "label": catalog[a["fault"]]["label"],
                       "raised_at": data.clock_str(inc, a.get("raised_min", 0) / 60.0)})
    return {
        "incident": inc, "status": operations.status(incident_id), "alarms": alarms,
        "restored_sites": st.get("restored_sites", {}),
        "dispatch": st.get("dispatch"),
        "events": st.get("events", [])[-30:],
    }


@app.get("/api/incidents/{incident_id}")
def incident(incident_id: str) -> dict:
    try:
        return _incident_view(incident_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------

class PlanRequest(BaseModel):
    weights: dict[str, float] | None = None
    team_ids: list[str] | None = None


@app.get("/api/plan/{incident_id}")
def get_plan(incident_id: str) -> dict:
    plan = data.load_latest_plan(incident_id)
    st = data.get_state(incident_id)
    if plan is None or plan.get("now_min") != st["clock_min"]:
        plan = engine.plan_incident(incident_id,
                                    weights=(plan or {}).get("weights"),
                                    team_ids=(plan or {}).get("teams_used"))
    return plan


@app.post("/api/plan/{incident_id}")
def make_plan(incident_id: str, req: PlanRequest) -> dict:
    return engine.plan_incident(incident_id, weights=req.weights, team_ids=req.team_ids or None)


@app.post("/api/compare/{incident_id}")
def compare(incident_id: str, req: PlanRequest) -> dict:
    return engine.compare_strategies(incident_id, weights=req.weights, team_ids=req.team_ids or None)


# ---------------------------------------------------------------------------
# Simulation / operations
# ---------------------------------------------------------------------------

class SiteAction(BaseModel):
    site_id: str
    note: str = ""


class ClockAction(BaseModel):
    minutes: int = 30


@app.post("/api/incidents/{incident_id}/inject")
def inject(incident_id: str) -> dict:
    return operations.inject_next(incident_id)


@app.post("/api/incidents/{incident_id}/advance")
def advance(incident_id: str, req: ClockAction) -> dict:
    return operations.advance_clock(incident_id, req.minutes)


@app.post("/api/incidents/{incident_id}/restore")
def restore(incident_id: str, req: SiteAction) -> dict:
    return operations.mark_restored(incident_id, req.site_id, req.note or "confirmed in console")


@app.post("/api/incidents/{incident_id}/remote-reset")
def remote_reset(incident_id: str, req: SiteAction) -> dict:
    return operations.remote_reset(incident_id, req.site_id)


@app.post("/api/incidents/{incident_id}/dispatch")
def dispatch(incident_id: str) -> dict:
    try:
        return operations.commit_dispatch(incident_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/incidents/{incident_id}/reset")
def reset(incident_id: str) -> dict:
    data.reset_state(incident_id)
    AGENT.new_thread(incident_id)
    return {"ok": True}


@app.get("/api/monitor/{incident_id}")
def live_monitor(incident_id: str) -> dict:
    """Live telemetry, MTTR vs baseline and revenue saved for the Monitor step."""
    from Financial_Agent.telco import monitor

    return monitor.monitor(incident_id, get_plan(incident_id))


@app.post("/api/compare/{incident_id}/decision")
def compare_at_decision(incident_id: str) -> dict:
    """Naive-strategy comparison frozen at dispatch time (falls back to a live comparison)."""
    st = data.get_state(incident_id)
    snap = st.get("comparison_at_dispatch")
    if snap:
        return {**snap, "frozen": True}
    c = engine.compare_strategies(incident_id)
    return {"at_min": st["clock_min"], "now_clock": c["now_clock"], "results": c["results"], "savings_vs": c["savings_vs"], "frozen": False}


@app.get("/api/road-leg")
def road_leg(a: str, b: str) -> dict:
    """Real road geometry between two "lat,lon" points, for drawing team routes.

    Never blocks on the GraphHopper rate limit: may answer {"source": "pending",
    "retry_after": s}; the map then keeps a straight line and asks again.
    """
    from Financial_Agent.telco import roads

    try:
        pa = tuple(float(x) for x in a.split(","))
        pb = tuple(float(x) for x in b.split(","))
    except ValueError:
        raise HTTPException(400, "a and b must be 'lat,lon'")
    if len(pa) != 2 or len(pb) != 2 or not all(-180 <= v <= 180 for v in pa + pb):
        raise HTTPException(400, "a and b must be 'lat,lon'")
    return roads.road_leg(pa, pb)


@app.get("/api/weather/grid")
def weather_grid(south: float, west: float, north: float, east: float, cols: int = 5, rows: int = 4) -> dict:
    """Live forecast on a grid covering the visible map area (map weather layer).

    Grid points snap to a fixed lattice so that small pans reuse cached forecasts.
    """
    import math

    from Financial_Agent.telco import context

    cols, rows = max(2, min(cols, 8)), max(2, min(rows, 6))
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise HTTPException(400, "Invalid bounds")
    span = max((east - west) / cols, (north - south) / rows)
    # Nice lattice step (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2...) close to the cell size.
    exp = 10 ** math.floor(math.log10(span))
    step = next(m * exp for m in (1, 2, 5, 10) if m * exp >= span * 0.9)
    lats = [round((i + 0.5) * step, 4) for i in range(math.floor(south / step), math.ceil(north / step))]
    lons = [round((j + 0.5) * step, 4) for j in range(math.floor(west / step), math.ceil(east / step))]
    points = [{"name": f"{la:.3f},{lo:.3f}", "lat": la, "lon": lo} for la in lats for lo in lons][:48]
    try:
        results = context.forecast_points(points, 12)
    except Exception as exc:  # noqa: BLE001
        return {"source": "Open-Meteo", "error": f"Weather service unavailable: {exc}", "points": []}
    for r in results:
        r.pop("hourly", None)
    return {"source": "Open-Meteo (live forecast, now)", "step_deg": step, "points": results}


@app.get("/api/context/{incident_id}")
def field_context(incident_id: str) -> dict:
    """Live weather forecast and latest news for an incident (same functions as the MCP server)."""
    from Financial_Agent.telco import context

    data.load_incident(incident_id)
    return {"weather": context.incident_weather(incident_id), "news": context.incident_news(incident_id)}


@app.post("/api/reset-all")
def reset_all() -> dict:
    """Reset every incident: state, plans, agent conversations and the briefs and work orders STEVIA wrote."""
    for inc_id in data.list_incident_ids():
        data.reset_state(inc_id)
        AGENT.new_thread(inc_id)
    AGENT.new_thread("general")
    removed = 0
    for folder in (data.STATE_DIR / "briefs", data.STATE_DIR / "dispatch"):
        if folder.is_dir():
            for f in folder.glob("*.md"):
                f.unlink()
                removed += 1
    return {"ok": True, "incidents": data.list_incident_ids(), "documents_removed": removed}


@app.get("/api/briefs/{incident_id}")
def briefs(incident_id: str) -> dict:
    out = []
    d = data.briefs_dir()
    for p in sorted(d.glob(f"{incident_id}*.md")):
        out.append({"name": p.name, "updated": p.stat().st_mtime, "markdown": p.read_text(encoding="utf-8")})
    disp = data.STATE_DIR / "dispatch"
    if disp.is_dir():
        for p in sorted(disp.glob(f"{incident_id}*.md")):
            out.append({"name": f"dispatch/{p.name}", "updated": p.stat().st_mtime,
                        "markdown": p.read_text(encoding="utf-8")})
    return {"briefs": out}


# ---------------------------------------------------------------------------
# Agent chat (DeepAgents graph, streamed over SSE, approvals in the browser)
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str
    incident_id: str | None = None


class ApprovalRequest(BaseModel):
    run_id: str
    decisions: list[dict[str, Any]]


class _Run:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.events: list[dict] = []
        self.done = False
        self.cond = threading.Condition()
        self.decisions: list[dict] | None = None

    def push(self, kind: str, **payload: Any) -> None:
        with self.cond:
            self.events.append({"type": kind, **payload})
            self.cond.notify_all()


class AgentHost:
    """Owns one DeepAgents graph and runs chat turns in worker threads."""

    def __init__(self) -> None:
        self._agent = None
        self._lock = threading.Lock()
        self.runs: dict[str, _Run] = {}
        self.threads: dict[str, str] = {}

    def agent(self):
        with self._lock:
            if self._agent is None:
                from Financial_Agent.core.agent import setup_agent
                self._agent = setup_agent(conversation_name="stevia-console")
            return self._agent

    def thread_for(self, incident_id: str | None) -> str:
        key = incident_id or "general"
        if key not in self.threads:
            self.new_thread(key)
        return self.threads[key]

    def new_thread(self, key: str) -> None:
        self.threads[key] = f"console-{key}-{uuid.uuid4().hex[:6]}"

    def start(self, message: str, incident_id: str | None) -> str:
        run = _Run(uuid.uuid4().hex[:10])
        self.runs[run.run_id] = run
        text = message
        if incident_id:
            text = f"[Console context: selected incident {incident_id}]\n{message}"
        threading.Thread(target=self._run, args=(run, text, self.thread_for(incident_id)),
                         daemon=True).start()
        return run.run_id

    def _run(self, run: _Run, text: str, thread_id: str) -> None:
        from langchain_core.messages import AIMessage, ToolMessage
        from langgraph.types import Command

        try:
            run.push("status", text="Starting agent...")
            agent = self.agent()
            config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 120}
            payload: Any = {"messages": [("user", text)]}
            seen: set[str] = set()
            for _round in range(20):
                interrupt_payload = None
                for event in agent.stream(payload, config=config, stream_mode="updates"):
                    if not isinstance(event, dict):
                        continue
                    for node, state in event.items():
                        if node == "__interrupt__":
                            interrupt_payload = state if isinstance(state, (list, tuple)) else (state,)
                            continue
                        if not isinstance(state, dict) or state.get("messages") is None:
                            continue
                        msgs = state["messages"]
                        try:
                            msgs = list(msgs) if not isinstance(msgs, str) else []
                        except TypeError:
                            msgs = []
                        for msg in msgs:
                            key = getattr(msg, "id", None) or str(id(msg))
                            if key in seen:
                                continue
                            seen.add(key)
                            if isinstance(msg, AIMessage):
                                content = msg.content
                                if isinstance(content, list):
                                    content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
                                if content and content.strip():
                                    run.push("assistant", text=content)
                                for tc in msg.tool_calls:
                                    run.push("tool_start", id=tc.get("id"), name=tc.get("name"),
                                             args=_short_args(tc.get("args", {})))
                            elif isinstance(msg, ToolMessage):
                                body = msg.content if isinstance(msg.content, str) else json.dumps(msg.content)[:4000]
                                run.push("tool_end", id=msg.tool_call_id, name=msg.name,
                                         preview=body[:1500])
                if not interrupt_payload:
                    break
                value = interrupt_payload[0].value
                actions = value.get("action_requests", [])
                decisions: list[dict | None] = [None] * len(actions)
                pending = []
                for i, act in enumerate(actions):
                    if act["name"] == "edit_file" and str(act["args"].get("file_path", "")).startswith("/workspace/"):
                        decisions[i] = {"type": "approve"}
                    else:
                        pending.append(i)
                if pending:
                    run.push("approval", actions=[{"index": i, "name": actions[i]["name"],
                                                    "args": _short_args(actions[i]["args"])} for i in pending])
                    with run.cond:
                        run.decisions = None
                        deadline = time.time() + 600
                        while run.decisions is None and time.time() < deadline:
                            run.cond.wait(timeout=1.0)
                    got = run.decisions or [{"type": "reject", "message": "No decision within 10 minutes"}] * len(pending)
                    for i, d in zip(pending, got):
                        decisions[i] = d
                    run.push("status", text="Decision received - resuming")
                payload = Command(resume={"decisions": decisions})
            run.push("done")
        except Exception as exc:  # noqa: BLE001
            logger.exception("agent run failed")
            run.push("error", text=f"{type(exc).__name__}: {exc}")
        finally:
            run.done = True
            with run.cond:
                run.cond.notify_all()


def _short_args(args: dict) -> dict:
    out = {}
    for k, v in (args or {}).items():
        s = v if isinstance(v, (int, float, bool)) or v is None else str(v)
        if isinstance(s, str) and len(s) > 400:
            s = s[:400] + "..."
        out[k] = s
    return out


AGENT = AgentHost()


@app.post("/api/agent/chat")
def agent_chat(req: ChatRequest) -> dict:
    if not req.message.strip():
        raise HTTPException(400, "Empty message")
    return {"run_id": AGENT.start(req.message.strip(), req.incident_id)}


@app.post("/api/agent/approve")
def agent_approve(req: ApprovalRequest) -> dict:
    run = AGENT.runs.get(req.run_id)
    if not run:
        raise HTTPException(404, "Unknown run")
    with run.cond:
        run.decisions = req.decisions
        run.cond.notify_all()
    return {"ok": True}


@app.post("/api/agent/new-thread")
def agent_new_thread(req: ChatRequest) -> dict:
    AGENT.new_thread(req.incident_id or "general")
    return {"ok": True}


@app.get("/api/agent/stream/{run_id}")
async def agent_stream(run_id: str) -> StreamingResponse:
    run = AGENT.runs.get(run_id)
    if not run:
        raise HTTPException(404, "Unknown run")

    async def gen():
        idx = 0
        last_ping = time.time()
        while True:
            while idx < len(run.events):
                ev = run.events[idx]
                idx += 1
                yield f"data: {json.dumps(ev)}\n\n"
                if ev["type"] in ("done", "error"):
                    return
            if run.done and idx >= len(run.events):
                return
            if time.time() - last_ping > 15:
                last_ping = time.time()
                yield ": ping\n\n"
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "llm_configured": bool(os.getenv("TOKENHUB_API_KEY") or os.getenv("LLM_API_KEY"))}
