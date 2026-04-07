import re
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage
from pathlib import Path
from tools import brave_search, search_flights, search_hotels, _format_price, FLIGHTS_DB, HOTELS_DB
from dotenv import load_dotenv

from logger import get_logger
from tracing import create_trace

load_dotenv()

log = get_logger("agent")

_BASE_DIR = Path(__file__).resolve().parent

with open(_BASE_DIR / "system_prompt.txt", "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    budget_calculated: bool
    has_new_search_results: bool


# LLM chỉ có search tools — KHÔNG có calculate_budget
search_tools = [search_flights, search_hotels, brave_search]
llm = ChatOpenAI(model="gpt-4o-mini")
llm_with_tools = llm.bind_tools(search_tools)


def agent_node(state: AgentState):
    messages = state["messages"]

    if not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages

    response = llm_with_tools.invoke(messages)

    if response.tool_calls:
        for tc in response.tool_calls:
            log.info("Tool call: %s(%s)", tc["name"], tc["args"])
    else:
        log.info("Trả lời trực tiếp (không gọi tool)")

    return {"messages": [response]}


_tool_executor = ToolNode(search_tools)


def tools_node(state: AgentState):
    """Execute search tools and flag that new results are available."""
    result = _tool_executor.invoke(state)
    _add_brave_hint_if_needed(state, result)
    result["has_new_search_results"] = True
    return result


def _add_brave_hint_if_needed(state: AgentState, tool_result: dict) -> None:
    """
    If any search tool returned "Không tìm thấy", append a hint to
    the ToolMessage telling the LLM to call brave_search next.
    This way brave_search appears as its own tool call in the UI.
    """
    last_message = state["messages"][-1]
    if not hasattr(last_message, "tool_calls") or not last_message.tool_calls:
        return

    search_calls = [tc for tc in last_message.tool_calls if tc["name"] in {"search_flights", "search_hotels"}]
    if not search_calls:
        return

    outputs = [str(m.content) for m in tool_result.get("messages", []) if hasattr(m, "content")]

    not_found_markers = {
        "search_flights": "Không tìm thấy chuyến bay",
        "search_hotels": "Không tìm thấy khách sạn",
    }
    retry_failure_markers = {
        "search_flights": "Lỗi khi chạy search_flights sau 3 lần thử",
        "search_hotels": "Lỗi khi chạy search_hotels sau 3 lần thử",
    }

    called_names = {tc["name"] for tc in search_calls}
    failed_names = set()
    for name in called_names:
        for out in outputs:
            if not_found_markers.get(name, "") in out or retry_failure_markers.get(name, "") in out:
                failed_names.add(name)
                break

    if not failed_names:
        return

    query = _build_brave_fallback_query(search_calls)
    log.warning(
        "No local data for %s — hinting LLM to call brave_search | suggested_query=%s",
        sorted(failed_names),
        query,
    )

    hint = (
        "\n\n⚠️ HỆ THỐNG: Dữ liệu nội bộ không có thông tin cho yêu cầu này. "
        "BẮT BUỘC gọi brave_search ngay với query phù hợp để tìm trên web. "
        f"Gợi ý query: \"{query}\""
    )
    last_tool_msg = tool_result["messages"][-1]
    last_tool_msg.content += hint


def _build_brave_fallback_query(search_calls: list[dict]) -> str:
    """Create a practical Brave query from failed search args."""
    origin = ""
    destination = ""
    city = ""
    for tc in search_calls:
        args = tc.get("args", {})
        if tc["name"] == "search_flights":
            origin = args.get("origin", origin)
            destination = args.get("destination", destination)
        elif tc["name"] == "search_hotels":
            city = args.get("city", city)

    destination_or_city = destination or city or "Việt Nam"
    if origin and destination:
        return (
            f"du lịch {destination} từ {origin} gợi ý lịch trình tiết kiệm, "
            f"khách sạn tốt, hoạt động nổi bật"
        )
    return f"du lịch {destination_or_city} gợi ý khách sạn, lịch trình, chi phí"


# ── Deterministic Budget Calculator ─────────────────────────


def _extract_budget(messages) -> int | None:
    """Extract total budget (VNĐ) from user's human messages."""
    for msg in messages:
        text = None
        if isinstance(msg, tuple) and msg[0] == "human":
            text = msg[1]
        elif hasattr(msg, "type") and msg.type == "human":
            text = msg.content
        if not text:
            continue

        match = re.search(r"(\d+)\s*triệu", text, re.IGNORECASE)
        if match:
            return int(match.group(1)) * 1_000_000

        match = re.search(r"(\d+)\s*tr\b", text, re.IGNORECASE)
        if match:
            return int(match.group(1)) * 1_000_000

        match = re.search(r"(\d{1,3}(?:\.\d{3})+)\s*(?:đ|vnđ|d)", text, re.IGNORECASE)
        if match:
            return int(match.group(1).replace(".", ""))

        match = re.search(r"(\d{7,})\s*(?:đ|vnđ|d|\s|$)", text, re.IGNORECASE)
        if match:
            return int(match.group(1))

    return None


def _extract_nights(messages) -> int:
    """Extract number of nights from user messages. Default: 2."""
    for msg in messages:
        text = None
        if isinstance(msg, tuple) and msg[0] == "human":
            text = msg[1]
        elif hasattr(msg, "type") and msg.type == "human":
            text = msg.content
        if not text:
            continue

        match = re.search(r"(\d+)\s*(?:đêm|night)", text, re.IGNORECASE)
        if match:
            return int(match.group(1))

    return 2


def _get_latest_search_params(messages):
    """Extract the latest search_flights / search_hotels args from tool calls."""
    flight_params = None
    hotel_params = None

    for msg in messages:
        if not hasattr(msg, "tool_calls"):
            continue
        for tc in msg.tool_calls:
            if tc["name"] == "search_flights":
                flight_params = tc["args"]
            elif tc["name"] == "search_hotels":
                hotel_params = tc["args"]

    return flight_params, hotel_params


def budget_calculator_node(state: AgentState):
    """Deterministic budget calculator — no LLM involved.

    Reads search params from tool calls, looks up raw DB data,
    and computes exact budget scenarios. All arithmetic is code,
    not natural language generation.
    """
    messages = state["messages"]

    total_budget = _extract_budget(messages)
    nights = _extract_nights(messages)
    flight_params, hotel_params = _get_latest_search_params(messages)

    log.info(
        "💰 Budget Calculator | budget=%s | nights=%d | flight=%s | hotel=%s",
        total_budget, nights, flight_params, hotel_params,
    )

    # ── Look up raw structured data from DB ──────────────────
    flights = []
    if flight_params:
        origin = flight_params.get("origin", "")
        dest = flight_params.get("destination", "")
        flights = FLIGHTS_DB.get((origin, dest), [])
        if not flights:
            flights = FLIGHTS_DB.get((dest, origin), [])

    hotels = []
    if hotel_params:
        city = hotel_params.get("city", "")
        max_price = hotel_params.get("max_price_per_night", 99_999_999)
        all_hotels = HOTELS_DB.get(city, [])
        hotels = [h for h in all_hotels if h["price_per_night"] <= max_price]
        hotels.sort(key=lambda x: x["price_per_night"])

    # ── Build deterministic report ───────────────────────────
    lines = [
        "📊 PHÂN TÍCH NGÂN SÁCH (tính toán tự động bởi hệ thống — không qua LLM)",
        "=" * 50,
    ]

    if total_budget:
        lines.append(f"💰 Ngân sách: {_format_price(total_budget)}")
    lines.append(f"🌙 Số đêm: {nights}")

    economy_flights = [f for f in flights if f["class"] == "economy"] or flights

    if economy_flights:
        lines.append("\n✈️ Vé máy bay (economy):")
        for f in sorted(economy_flights, key=lambda x: x["price"]):
            lines.append(f"  - {f['airline']}: {_format_price(f['price'])}")

    if hotels:
        lines.append(f"\n🏨 Khách sạn ({nights} đêm):")
        for h in hotels:
            total_hotel = h["price_per_night"] * nights
            lines.append(
                f"  - {h['name']} ({h['stars']}⭐): "
                f"{_format_price(h['price_per_night'])}/đêm × {nights} = {_format_price(total_hotel)}"
            )

    # ── Combo scenarios (chỉ khi có cả flight + hotel + budget) ──
    if economy_flights and hotels and total_budget:
        cheapest_flight = min(economy_flights, key=lambda x: x["price"])

        lines.append(f"\n📋 CÁC PHƯƠNG ÁN (vé rẻ nhất: {cheapest_flight['airline']} {_format_price(cheapest_flight['price'])}):")
        lines.append("-" * 50)

        for hotel in hotels:
            flight_cost = cheapest_flight["price"]
            hotel_cost = hotel["price_per_night"] * nights
            total = flight_cost + hotel_cost
            remaining = total_budget - total

            if remaining >= 0:
                status = f"✅ Còn {_format_price(remaining)} cho ăn uống, tham quan"
            else:
                status = f"⚠️ VƯỢT ngân sách {_format_price(abs(remaining))}"

            lines.append(
                f"  ▸ {cheapest_flight['airline']} + {hotel['name']} ({hotel['stars']}⭐)"
            )
            lines.append(
                f"    {_format_price(flight_cost)} + {_format_price(hotel_cost)} "
                f"= {_format_price(total)} → {status}"
            )

        lines.append("-" * 50)

        min_total = cheapest_flight["price"] + hotels[0]["price_per_night"] * nights
        lines.append(f"💡 Chi phí thấp nhất: {_format_price(min_total)}")
        lines.append(f"💡 Còn lại tối đa: {_format_price(total_budget - min_total)}")

    budget_report = "\n".join(lines)
    log.info("Budget report generated:\n%s", budget_report)

    return {
        "messages": [SystemMessage(content=budget_report)],
        "budget_calculated": True,
    }


# ── Graph Routing ────────────────────────────────────────────


def route_after_agent(state: AgentState):
    """
    Routing logic:
      1. Agent muốn gọi tool  → "tools"
      2. Có search results mới + user có ngân sách + chưa tính → "budget_calculator"
      3. Còn lại → END
    """
    last_message = state["messages"][-1]

    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"

    if (
        state.get("has_new_search_results", False)
        and not state.get("budget_calculated", False)
        and _extract_budget(state["messages"]) is not None
    ):
        return "budget_calculator"

    return END


# ── Build Graph ──────────────────────────────────────────────
#
#   START → agent ─┬─ has tool_calls ──→ tools ──→ agent (loop)
#                   ├─ search done + budget needed ──→ budget_calculator ──→ agent
#                   └─ otherwise ──→ END
#

builder = StateGraph(AgentState)
builder.add_node("agent", agent_node)
builder.add_node("tools", tools_node)
builder.add_node("budget_calculator", budget_calculator_node)

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route_after_agent)
builder.add_edge("tools", "agent")
builder.add_edge("budget_calculator", "agent")

graph = builder.compile()


def invoke_with_tracing(user_input: str, session_id: str | None = None,
                        messages: list | None = None):
    """Invoke graph với tracing tự động.

    Returns (result, trace) — trace chứa toàn bộ spans đã ghi.
    """
    trace, handler = create_trace(user_input, session_id)

    input_messages = messages if messages is not None else [("human", user_input)]

    try:
        result = graph.invoke(
            {"messages": input_messages},
            config={"callbacks": [handler]},
        )
        final_content = result["messages"][-1].content
        trace.finish(final_response=final_content)
        return result, trace
    except Exception as e:
        log.error("Graph invoke lỗi: %s", e, exc_info=True)
        trace.finish(final_response=f"ERROR: {e}")
        raise


if __name__ == "__main__":
    print("=" * 60)
    print("  TravelBuddy — Trợ lý Du lịch Thông minh")
    print("  Gõ 'quit' để thoát")
    print("=" * 60)
    log.info("CLI chat loop started")

    while True:
        user_input = input("\nBạn: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            log.info("User thoát chat")
            print("Cảm ơn bạn đã sử dụng TravelBuddy! Chúc bạn có chuyến đi vui vẻ! 👋")
            break
        if not user_input:
            continue

        print("\n⏳ TravelBuddy đang suy nghĩ...")
        result, trace = invoke_with_tracing(user_input, session_id="cli")
        final = result["messages"][-1]
        print(f"\nTravelBuddy: {final.content}")
        print(f"\n📊 Trace ID: {trace.trace_id} | Thời gian: {trace.total_duration_ms}ms | Spans: {len(trace.spans)}")
