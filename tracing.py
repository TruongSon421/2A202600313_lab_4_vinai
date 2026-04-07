"""Custom tracing cho TravelBuddy agent.

Ghi lại toàn bộ luồng xử lý (LLM calls, tool calls, errors)
vào file JSON theo từng conversation trace.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

from logger import get_logger, LOGS_DIR

log = get_logger("tracing")

TRACES_DIR = LOGS_DIR / "traces"
TRACES_DIR.mkdir(exist_ok=True)


class _Span:
    __slots__ = ("span_id", "parent_id", "name", "kind", "start", "end", "metadata", "error")

    def __init__(self, name: str, kind: str, parent_id: str | None = None):
        self.span_id = uuid.uuid4().hex[:12]
        self.parent_id = parent_id
        self.name = name
        self.kind = kind
        self.start = time.perf_counter()
        self.end: float | None = None
        self.metadata: dict[str, Any] = {}
        self.error: str | None = None

    def finish(self):
        self.end = time.perf_counter()

    @property
    def duration_ms(self) -> float | None:
        if self.end is None:
            return None
        return round((self.end - self.start) * 1000, 2)

    def to_dict(self) -> dict:
        d = {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "duration_ms": self.duration_ms,
            "metadata": self.metadata,
        }
        if self.error:
            d["error"] = self.error
        return d


class Trace:
    """Một trace đại diện cho một lần invoke graph hoàn chỉnh."""

    def __init__(self, user_input: str, session_id: str | None = None):
        self.trace_id = uuid.uuid4().hex[:16]
        self.session_id = session_id
        self.user_input = user_input
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.spans: list[_Span] = []
        self._start = time.perf_counter()
        self.total_duration_ms: float | None = None
        self.final_response: str | None = None
        log.info("Trace %s bắt đầu | session=%s | input=%r",
                 self.trace_id, self.session_id, user_input[:120])

    def add_span(self, name: str, kind: str, parent_id: str | None = None) -> _Span:
        span = _Span(name, kind, parent_id)
        self.spans.append(span)
        return span

    def finish(self, final_response: str | None = None):
        self.total_duration_ms = round((time.perf_counter() - self._start) * 1000, 2)
        self.final_response = final_response
        log.info("Trace %s hoàn thành | %s ms | spans=%d",
                 self.trace_id, self.total_duration_ms, len(self.spans))
        self._save()

    def _save(self):
        data = {
            "trace_id": self.trace_id,
            "session_id": self.session_id,
            "created_at": self.created_at,
            "user_input": self.user_input,
            "total_duration_ms": self.total_duration_ms,
            "final_response": self.final_response,
            "spans": [s.to_dict() for s in self.spans],
        }
        filename = TRACES_DIR / f"{self.trace_id}.json"
        filename.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        log.debug("Trace saved → %s", filename)


class TracingCallbackHandler(BaseCallbackHandler):
    """LangChain callback handler tự động ghi span cho LLM và Tool calls."""

    def __init__(self, trace: Trace):
        super().__init__()
        self.trace = trace
        self._run_spans: dict[str, _Span] = {}

    # ── LLM ──────────────────────────────────────────────────
    def on_llm_start(self, serialized: dict, prompts: list[str], *, run_id, **kwargs):
        model = serialized.get("kwargs", {}).get("model_name", "unknown")
        span = self.trace.add_span(f"llm:{model}", "llm")
        span.metadata["model"] = model
        span.metadata["prompt_tokens_est"] = sum(len(p) for p in prompts)
        self._run_spans[str(run_id)] = span
        log.debug("  LLM start | model=%s | run=%s", model, run_id)

    def on_chat_model_start(self, serialized: dict, messages: list, *, run_id, **kwargs):
        model = serialized.get("kwargs", {}).get("model_name",
                serialized.get("id", ["unknown"])[-1])
        span = self.trace.add_span(f"llm:{model}", "llm")
        span.metadata["model"] = model
        span.metadata["message_count"] = sum(len(m) for m in messages)
        self._run_spans[str(run_id)] = span
        log.debug("  ChatModel start | model=%s | run=%s", model, run_id)

    def on_llm_end(self, response: LLMResult, *, run_id, **kwargs):
        span = self._run_spans.pop(str(run_id), None)
        if span:
            span.finish()
            if response.llm_output:
                token_usage = response.llm_output.get("token_usage", {})
                if token_usage:
                    span.metadata["token_usage"] = token_usage
            log.debug("  LLM end | %s ms | run=%s", span.duration_ms, run_id)

    def on_llm_error(self, error: BaseException, *, run_id, **kwargs):
        span = self._run_spans.pop(str(run_id), None)
        if span:
            span.finish()
            span.error = str(error)
        log.error("  LLM error | %s | run=%s", error, run_id)

    # ── Tool ─────────────────────────────────────────────────
    def on_tool_start(self, serialized: dict, input_str: str, *, run_id, **kwargs):
        tool_name = serialized.get("name", "unknown_tool")
        span = self.trace.add_span(f"tool:{tool_name}", "tool")
        span.metadata["tool"] = tool_name
        span.metadata["input"] = input_str[:500]
        self._run_spans[str(run_id)] = span
        log.info("  Tool start: %s | input=%s", tool_name, input_str[:200])

    def on_tool_end(self, output: str, *, run_id, **kwargs):
        span = self._run_spans.pop(str(run_id), None)
        if span:
            span.finish()
            span.metadata["output"] = output[:500] if isinstance(output, str) else str(output)[:500]
            log.info("  Tool end: %s | %s ms | output=%s",
                     span.name, span.duration_ms, str(output)[:150])

    def on_tool_error(self, error: BaseException, *, run_id, **kwargs):
        span = self._run_spans.pop(str(run_id), None)
        if span:
            span.finish()
            span.error = str(error)
        log.error("  Tool error | %s | run=%s", error, run_id)


def create_trace(user_input: str, session_id: str | None = None) -> tuple[Trace, TracingCallbackHandler]:
    """Tạo Trace + callback handler sẵn sàng truyền vào graph.invoke()."""
    trace = Trace(user_input, session_id)
    handler = TracingCallbackHandler(trace)
    return trace, handler
