"""Agent KHÔNG sử dụng function tools — LLM trả lời thuần dựa trên system prompt.

Dùng để so sánh chất lượng phản hồi giữa agent có tools và không có tools.
"""

from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langchain_core.messages import SystemMessage

from agent import llm, SYSTEM_PROMPT
from logger import get_logger
from tracing import create_trace

log = get_logger("agent_no_tools")

NO_TOOLS_ADDENDUM = """
LƯU Ý QUAN TRỌNG: Bạn KHÔNG có quyền truy cập vào bất kỳ công cụ (tool) nào.
Bạn KHÔNG thể tra cứu chuyến bay, khách sạn, hay tính ngân sách tự động.
Hãy trả lời dựa trên kiến thức chung của bạn và thông báo rõ ràng rằng thông tin
bạn cung cấp là ước tính/tham khảo, không phải dữ liệu tra cứu trực tiếp từ hệ thống.
"""

SYSTEM_PROMPT_NO_TOOLS = SYSTEM_PROMPT + NO_TOOLS_ADDENDUM


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


def agent_node(state: AgentState):
    messages = state["messages"]

    if not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT_NO_TOOLS)] + messages

    response = llm.invoke(messages)
    log.info("Trả lời trực tiếp (không có tools)")
    return {"messages": [response]}


builder = StateGraph(AgentState)
builder.add_node("agent", agent_node)
builder.add_edge(START, "agent")
builder.add_edge("agent", END)

graph_no_tools = builder.compile()


def invoke_no_tools_with_tracing(user_input: str, session_id: str | None = None,
                                  messages: list | None = None):
    """Invoke graph KHÔNG có tools, với tracing tự động.

    Returns (result, trace).
    """
    trace, handler = create_trace(user_input, session_id)

    input_messages = messages if messages is not None else [("human", user_input)]

    try:
        result = graph_no_tools.invoke(
            {"messages": input_messages},
            config={"callbacks": [handler]},
        )
        final_content = result["messages"][-1].content
        trace.finish(final_response=final_content)
        return result, trace
    except Exception as e:
        log.error("Graph invoke (no tools) lỗi: %s", e, exc_info=True)
        trace.finish(final_response=f"ERROR: {e}")
        raise


if __name__ == "__main__":
    print("=" * 60)
    print("  TravelBuddy — Chế độ KHÔNG Tools")
    print("  Gõ 'quit' để thoát")
    print("=" * 60)
    log.info("CLI chat loop (no tools) started")

    while True:
        user_input = input("\nBạn: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            log.info("User thoát chat")
            print("Tạm biệt! 👋")
            break
        if not user_input:
            continue

        print("\n⏳ TravelBuddy (no tools) đang suy nghĩ...")
        result, trace = invoke_no_tools_with_tracing(user_input, session_id="cli-no-tools")
        final = result["messages"][-1]
        print(f"\nTravelBuddy: {final.content}")
        print(f"\n📊 Trace ID: {trace.trace_id} | Thời gian: {trace.total_duration_ms}ms | Spans: {len(trace.spans)}")
