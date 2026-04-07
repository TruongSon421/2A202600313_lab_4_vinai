import asyncio
import json
import uuid
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from langchain_core.messages import HumanMessage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent import graph, invoke_with_tracing
from agent_no_tools import graph_no_tools, invoke_no_tools_with_tracing
from logger import get_logger, LOGS_DIR
from tracing import TRACES_DIR

log = get_logger("api")

app = FastAPI(title="TravelBuddy API")

sessions: dict[str, list] = {}


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    mode: str = "tools"  # "tools" hoặc "no_tools"


class ResetRequest(BaseModel):
    session_id: str


@app.middleware("http")
async def log_requests(request: Request, call_next):
    log.info("→ %s %s", request.method, request.url.path)
    response = await call_next(request)
    log.info("← %s %s [%s]", request.method, request.url.path, response.status_code)
    return response


@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = Path(__file__).resolve().parent / "static" / "index.html"
    return html_path.read_text("utf-8")


@app.post("/api/chat")
async def chat(req: ChatRequest):
    mode = req.mode if req.mode in ("tools", "no_tools") else "tools"
    sid = req.session_id or str(uuid.uuid4())
    log.info("Chat request | mode=%s | session=%s | message=%r", mode, sid, req.message[:120])

    session_key = f"{sid}:{mode}"
    if session_key not in sessions:
        sessions[session_key] = []

    sessions[session_key].append(HumanMessage(content=req.message))
    n_input = len(sessions[session_key])

    invoke_fn = invoke_with_tracing if mode == "tools" else invoke_no_tools_with_tracing

    try:
        result, trace = await asyncio.to_thread(
            invoke_fn,
            req.message,
            session_id=sid,
            messages=list(sessions[session_key]),
        )
    except Exception as e:
        sessions[session_key].pop()
        log.error("Chat error | mode=%s | session=%s | %s", mode, sid, e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

    all_messages = list(result["messages"])
    sessions[session_key] = all_messages

    new_messages = all_messages[n_input:]

    tool_calls = []
    tool_results: dict[str, str] = {}
    for msg in new_messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                tool_calls.append({
                    "id": tc.get("id", ""),
                    "name": tc["name"],
                    "args": tc.get("args", {}),
                })
        if msg.type == "tool":
            tool_results[getattr(msg, "tool_call_id", "")] = msg.content

    tools_detail = []
    for tc in tool_calls:
        tools_detail.append({
            "name": tc["name"],
            "args": tc["args"],
            "output": tool_results.get(tc["id"], ""),
        })

    budget_analysis = None
    for msg in new_messages:
        if msg.type == "system" and "PHÂN TÍCH NGÂN SÁCH" in msg.content:
            budget_analysis = msg.content
            break

    log.info("Chat response | mode=%s | session=%s | trace=%s | tools=%d | budget=%s | duration=%sms",
             mode, sid, trace.trace_id, len(tools_detail),
             "yes" if budget_analysis else "no", trace.total_duration_ms)

    return {
        "session_id": sid,
        "mode": mode,
        "response": all_messages[-1].content,
        "tool_calls": tools_detail,
        "budget_analysis": budget_analysis,
        "trace_id": trace.trace_id,
        "duration_ms": trace.total_duration_ms,
    }


@app.post("/api/reset")
async def reset_session(req: ResetRequest):
    sid = req.session_id
    keys_to_remove = [k for k in sessions if k == sid or k.startswith(f"{sid}:")]
    for k in keys_to_remove:
        del sessions[k]
    log.info("Session reset | session=%s | cleared=%d", sid, len(keys_to_remove))
    return {"status": "ok"}


@app.get("/api/traces")
async def list_traces(limit: int = 20):
    """Liệt kê các trace gần nhất."""
    trace_files = sorted(TRACES_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    traces = []
    for tf in trace_files[:limit]:
        data = json.loads(tf.read_text("utf-8"))
        traces.append({
            "trace_id": data["trace_id"],
            "session_id": data.get("session_id"),
            "created_at": data["created_at"],
            "user_input": data["user_input"][:100],
            "total_duration_ms": data.get("total_duration_ms"),
            "span_count": len(data.get("spans", [])),
        })
    return {"traces": traces}


@app.get("/api/traces/{trace_id}")
async def get_trace(trace_id: str):
    """Xem chi tiết một trace."""
    trace_file = TRACES_DIR / f"{trace_id}.json"
    if not trace_file.exists():
        raise HTTPException(status_code=404, detail="Trace not found")
    data = json.loads(trace_file.read_text("utf-8"))
    return data


@app.get("/api/logs")
async def get_logs(lines: int = 100):
    """Xem các dòng log gần nhất."""
    log_files = sorted(LOGS_DIR.glob("travelbuddy_*.log"), key=lambda f: f.stat().st_mtime, reverse=True)
    if not log_files:
        return {"logs": []}
    content = log_files[0].read_text("utf-8")
    all_lines = content.strip().split("\n")
    return {"log_file": log_files[0].name, "lines": all_lines[-lines:]}
