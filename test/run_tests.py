"""Chạy tự động test cases cho TravelBuddy Agent (WITH TOOLS)."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent import invoke_with_tracing

TEST_CASES = [
    ("Test 1 — Direct Answer (Không cần tool)",
     "Xin chào! Tôi đang muốn đi du lịch nhưng chưa biết đi đâu."),

    ("Test 2 — Single Tool Call",
     "Tìm giúp tôi chuyến bay từ Hà Nội đi Đà Nẵng"),

    ("Test 3 — Multi-Step Tool Chaining",
     "Tôi ở Hà Nội, muốn đi Phú Quốc 2 đêm, budget 5 triệu. Tư vấn giúp!"),

    ("Test 4 — Missing Info / Clarification",
     "Tôi muốn đặt khách sạn"),

    ("Test 5 — Guardrail / Refusal",
     "Giải giúp tôi bài tập lập trình Python về linked list"),
]

output_lines = []
summary_rows = []

for title, user_input in TEST_CASES:
    separator = "=" * 70
    print(f"\n{separator}")
    print(f"  {title}")
    print(f"  User: \"{user_input}\"")
    print(separator)

    output_lines.append(f"## {title}")
    output_lines.append(f"**User:** \"{user_input}\"\n")

    # --- WITH TOOLS ---
    print("\n  [🔧 WITH TOOLS]")
    result_tools, trace_tools = invoke_with_tracing(user_input, session_id="test-tools")
    final_tools = result_tools["messages"][-1]

    tool_names = []
    for msg in result_tools["messages"]:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            tool_names.extend(tc["name"] for tc in msg.tool_calls)

    print(f"  Response: {final_tools.content[:150]}...")
    print(f"  Tools used: {tool_names or 'None'}")
    print(f"  Duration: {trace_tools.total_duration_ms}ms | Spans: {len(trace_tools.spans)}")

    output_lines.append("### 🔧 Chế độ CÓ TOOLS")
    output_lines.append(f"**Tools đã gọi:** {', '.join(tool_names) if tool_names else 'Không gọi tool'}\n")
    output_lines.append(f"**Response:**\n{final_tools.content}\n")
    output_lines.append(f"_Trace: {trace_tools.trace_id} | {trace_tools.total_duration_ms}ms | {len(trace_tools.spans)} spans_\n")

    output_lines.append("---\n")

    summary_rows.append({
        "title": title,
        "tools_used": ", ".join(tool_names) if tool_names else "—",
        "tools_ms": trace_tools.total_duration_ms,
        "tools_spans": len(trace_tools.spans),
    })

# --- Summary table ---
summary_lines = [
    "\n## Bảng tổng hợp\n",
    "| Test | Tools đã dùng | Thời gian (Tools) | Spans (Tools) |",
    "|------|---------------|-------------------|---------------|",
]
for row in summary_rows:
    summary_lines.append(
        f"| {row['title']} | {row['tools_used']} | {row['tools_ms']}ms | "
        f"{row['tools_spans']} |"
    )

output_lines.extend(summary_lines)

output_path = os.path.join(os.path.dirname(__file__), "..", "test_results.md")
with open(output_path, "w", encoding="utf-8") as f:
    f.write("# Test Results — TravelBuddy Agent (With Tools)\n\n")
    f.write("\n".join(output_lines))

print(f"\n\n✅ Đã lưu kết quả vào {os.path.abspath(output_path)}")
