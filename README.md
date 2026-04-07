# TravelBuddy — Trợ lý Du lịch Thông minh

Ứng dụng AI Agent hỗ trợ tư vấn du lịch Việt Nam, xây dựng bằng **LangGraph** + **LangChain** + **FastAPI**. Agent có khả năng tìm kiếm chuyến bay, khách sạn, phân tích ngân sách tự động, và fallback tìm kiếm web qua Brave Search API khi dữ liệu nội bộ không đủ.

## Tính năng đã hoàn thành

### 1. AI Agent với Tool Calling (LangGraph)

- **State Graph** với 3 node: `agent` → `tools` → `budget_calculator`, điều phối bởi conditional routing
- Agent sử dụng **GPT-4o-mini** với function calling để quyết định khi nào gọi tool
- Hỗ trợ **multi-turn conversation** — giữ ngữ cảnh giữa các lượt hội thoại

#### Kiến trúc Graph

```
START → agent ─┬─ has tool_calls ──→ tools ──→ agent (loop)
               ├─ search done + budget needed ──→ budget_calculator ──→ agent
               └─ otherwise ──→ END
```

### 2. Tool System (3 search tools + 1 deterministic calculator)

| Tool | Mô tả |
|------|--------|
| `search_flights` | Tìm chuyến bay giữa hai thành phố (mock data: HN↔ĐN, HN↔PQ, HN↔HCM, HCM↔ĐN, HCM↔PQ) |
| `search_hotels` | Tìm khách sạn theo thành phố và giá tối đa/đêm (mock data: Đà Nẵng, Phú Quốc, HCM) |
| `brave_search` | Tìm kiếm web qua Brave Search API — fallback khi dữ liệu nội bộ không có |
| `budget_calculator` | Node tính toán ngân sách **deterministic** (code thuần, không qua LLM) — tự động chạy khi có search results + user có budget |

Tất cả tool đều có **retry mechanism** (tối đa 3 lần) với exponential backoff.

### 3. Brave Search Fallback tự động

Khi `search_flights` hoặc `search_hotels` không tìm thấy dữ liệu cho thành phố/tuyến bay yêu cầu, hệ thống **tự động inject hint** vào ToolMessage để LLM gọi `brave_search` tìm kiếm thông tin thay thế trên web.

### 4. Budget Calculator (Deterministic)

- Trích xuất ngân sách từ tin nhắn user (hỗ trợ: "5 triệu", "5tr", "5.000.000đ", "5000000")
- Trích xuất số đêm (mặc định 2 đêm nếu không nói rõ)
- Tra cứu trực tiếp từ DB để tính toán chính xác — **không dùng LLM** để tính số
- Sinh báo cáo dạng bảng với các phương án combo (vé + khách sạn) và so sánh ngân sách

### 5. Agent No-Tools (để so sánh)

- Phiên bản agent **không có tool** — chỉ dùng kiến thức sẵn có của LLM
- Dùng để so sánh chất lượng phản hồi giữa agent có tools vs không có tools
- Cùng system prompt + thêm lưu ý rằng không có quyền truy cập tool

### 6. Web UI (FastAPI + HTML/JS)

- Giao diện chat đẹp, responsive, hỗ trợ mobile
- **Toggle mode**: Có Tools / Không Tools — so sánh trực quan hai chế độ
- Hiển thị **tool calls detail** (click vào badge để xem input/output của từng tool)
- Hiển thị **thời gian xử lý** (duration) cho mỗi response
- Render Markdown trong câu trả lời
- Suggestion buttons cho các câu hỏi mẫu

### 7. API Endpoints

| Method | Endpoint | Mô tả |
|--------|----------|--------|
| `GET` | `/` | Web UI |
| `POST` | `/api/chat` | Gửi tin nhắn chat (hỗ trợ mode `tools` / `no_tools`) |
| `POST` | `/api/reset` | Reset session |
| `GET` | `/api/traces` | Liệt kê các trace gần nhất |
| `GET` | `/api/traces/{id}` | Xem chi tiết một trace |
| `GET` | `/api/logs` | Xem log gần nhất |

### 8. Custom Tracing System

- Tự xây dựng **Trace + Span** model (không phụ thuộc LangSmith)
- Tích hợp qua `LangChain BaseCallbackHandler` — tự động ghi span cho mỗi LLM call và Tool call
- Lưu trace thành file JSON trong `logs/traces/`
- Ghi nhận: trace_id, session_id, thời gian, token usage, input/output của tool, lỗi
- API endpoint để xem lại trace

### 9. Logging System

- Structured logging với format: `timestamp | level | module | message`
- Output ra cả **console** (INFO+) và **file** (DEBUG+)
- Log file theo ngày: `logs/travelbuddy_YYYY-MM-DD.log`

### 10. System Prompt Engineering

- Persona: trợ lý du lịch thân thiện, am hiểu du lịch Việt Nam
- Rules chi tiết: khi nào gọi tool, cách xử lý follow-up, format giá tiền
- Guardrails: từ chối yêu cầu ngoài phạm vi du lịch, không bịa dữ liệu, không tự tính toán số tiền
- Hướng dẫn xử lý fallback khi dữ liệu nội bộ không đủ

### 11. Automated Testing

- 5 test cases tự động:
  1. **Direct Answer** — không cần tool
  2. **Single Tool Call** — gọi 1 tool
  3. **Multi-Step Tool Chaining** — gọi nhiều tool + budget calculator
  4. **Missing Info / Clarification** — hỏi lại thông tin thiếu
  5. **Guardrail / Refusal** — từ chối câu hỏi ngoài phạm vi
- Kết quả ghi ra file `test_results.md` với bảng tổng hợp

## Cấu trúc project

```
lab04_agent/
├── agent.py              # Agent chính với LangGraph (tools + budget calculator)
├── agent_no_tools.py     # Agent so sánh (không có tools)
├── app.py                # FastAPI server + API endpoints
├── tools.py              # Tool definitions + mock data (flights, hotels, brave search)
├── tracing.py            # Custom tracing system (Trace, Span, CallbackHandler)
├── logger.py             # Logging configuration
├── system_prompt.txt     # System prompt cho agent
├── static/
│   └── index.html        # Web UI (single-page chat interface)
├── test/
│   ├── run_tests.py      # Automated test runner
│   └── test_api.py       # API connectivity test
├── test_results.md       # Kết quả test
├── pyproject.toml        # Dependencies (uv)
├── uv.lock               # Lock file
└── .env                  # API keys (OPENAI_API_KEY, BRAVE_SEARCH_API_KEY)
```

## Cài đặt & Chạy

### Yêu cầu

- Python >= 3.13
- [uv](https://docs.astral.sh/uv/) (package manager)

### Cài đặt

```bash
cd lab04_agent
uv sync
```

### Cấu hình

Tạo file `.env`:

```env
OPENAI_API_KEY=sk-...
BRAVE_SEARCH_API_KEY=BSA...
```

### Chạy Web Server

```bash
uv run uvicorn app:app --reload --port 8000
```

Truy cập: http://localhost:8000

### Chạy CLI Chat

```bash
uv run python agent.py          # Có tools
uv run python agent_no_tools.py # Không tools
```

### Chạy Test

```bash
uv run python test/run_tests.py
```

## Kết quả Test

| Test | Tools đã dùng | Thời gian | Spans |
|------|---------------|-----------|-------|
| Direct Answer | — | ~10.8s | 1 |
| Single Tool Call | search_flights | ~10.3s | 3 |
| Multi-Step Tool Chaining | search_flights, search_hotels | ~25.1s | 5 |
| Missing Info / Clarification | — | ~4.1s | 1 |
| Guardrail / Refusal | — | ~2.0s | 1 |

## Tech Stack

- **LLM**: OpenAI GPT-4o-mini (qua LangChain)
- **Agent Framework**: LangGraph (StateGraph, conditional routing)
- **Web Framework**: FastAPI + Uvicorn
- **Web Search**: Brave Search API
- **Frontend**: Vanilla HTML/CSS/JS + Marked.js (Markdown rendering)
- **Tracing**: Custom-built (LangChain BaseCallbackHandler)
- **Package Manager**: uv
