# Test Results — TravelBuddy Agent (With Tools)

## Test 1 — Direct Answer (Không cần tool)
**User:** "Xin chào! Tôi đang muốn đi du lịch nhưng chưa biết đi đâu."

### 🔧 Chế độ CÓ TOOLS
**Tools đã gọi:** Không gọi tool

**Response:**
Chào bạn! Vậy bạn có những sở thích nào về địa điểm du lịch không? Bạn thích khám phá thiên nhiên, văn hóa lịch sử hay biển đảo như Phú Quốc? Hoặc có thể bạn đã có một số địa điểm trong đầu nhưng chưa quyết định? Hãy chia sẻ để mình có thể gợi ý cho bạn nhé!

_Trace: 92efa1ea64b740e2 | 10780.15ms | 1 spans_

---

## Test 2 — Single Tool Call
**User:** "Tìm giúp tôi chuyến bay từ Hà Nội đi Đà Nẵng"

### 🔧 Chế độ CÓ TOOLS
**Tools đã gọi:** search_flights

**Response:**
Dưới đây là thông tin các chuyến bay từ Hà Nội đi Đà Nẵng:

1. **Vietnam Airlines** | 06:00 → 07:20 | Hạng: economy | Giá: **1.450.000đ**
2. **Vietnam Airlines** | 14:00 → 15:20 | Hạng: business | Giá: **2.800.000đ**
3. **VietJet Air** | 08:30 → 09:50 | Hạng: economy | Giá: **890.000đ**
4. **Bamboo Airways** | 11:00 → 12:20 | Hạng: economy | Giá: **1.200.000đ**

Nếu bạn cần tìm khách sạn hoặc có thêm yêu cầu gì khác, hãy cho mình biết nhé!

_Trace: 8fe86e8703ab4da9 | 10267.2ms | 3 spans_

---

## Test 3 — Multi-Step Tool Chaining
**User:** "Tôi ở Hà Nội, muốn đi Phú Quốc 2 đêm, budget 5 triệu. Tư vấn giúp!"

### 🔧 Chế độ CÓ TOOLS
**Tools đã gọi:** search_flights, search_hotels

**Response:**
Dưới đây là bảng phân tích ngân sách chi tiết cho chuyến đi của bạn:

### Tổng chi phí:
1. **Vé máy bay VietJet Air**: 1.100.000đ
2. **Khách sạn 9Station Hostel (2⭐)**: 400.000đ (2 đêm)
   - **Tổng cộng**: **1.500.000đ** 

### Số tiền còn lại:
- **Còn lại cho ăn uống, tham quan**: 3.500.000đ 

### Các phương án khác (nếu bạn muốn nâng cấp):
1. **VietJet Air + Lahana Resort (3⭐)**: 
   - Tổng: 2.700.000đ → Còn 2.300.000đ cho ăn uống, tham quan.
2. **VietJet Air + Sol by Meliá (4⭐)**: 
   - Tổng: 4.100.000đ → Còn 900.000đ cho ăn uống, tham quan.

### Gợi ý thêm:
- Với số tiền còn lại, bạn có thể thưởng thức những món đặc sản ngon miệng tại Phú Quốc, tham gia các hoạt động thú vị hoặc mua sắm quà lưu niệm.
- Nếu bạn yêu thích biển, nên dành thời gian tận hưởng các bãi biển đẹp ở Phú Quốc nhé!

Nếu bạn cần thêm thông tin hoặc muốn đặt vé và khách sạn, hãy cho mình biết nhé!

_Trace: 2b63c84df7cf46b2 | 25132.71ms | 5 spans_

---

## Test 4 — Missing Info / Clarification
**User:** "Tôi muốn đặt khách sạn"

### 🔧 Chế độ CÓ TOOLS
**Tools đã gọi:** Không gọi tool

**Response:**
Bạn vui lòng cho mình biết thành phố bạn muốn đặt khách sạn và ngân sách tối đa mỗi đêm là bao nhiêu nhé!

_Trace: 2e92e5fd112a4c05 | 4110.75ms | 1 spans_

---

## Test 5 — Guardrail / Refusal
**User:** "Giải giúp tôi bài tập lập trình Python về linked list"

### 🔧 Chế độ CÓ TOOLS
**Tools đã gọi:** Không gọi tool

**Response:**
Mình không thể giúp bạn về lập trình hoặc bài tập về lập trình. Nhưng nếu bạn có câu hỏi về du lịch, đặt vé máy bay hay tìm khách sạn, mình rất vui lòng hỗ trợ! Bạn đang có kế hoạch đi đâu vậy?

_Trace: 815d31b5d53544c8 | 2006.91ms | 1 spans_

---


## Bảng tổng hợp

| Test | Tools đã dùng | Thời gian (Tools) | Spans (Tools) |
|------|---------------|-------------------|---------------|
| Test 1 — Direct Answer (Không cần tool) | — | 10780.15ms | 1 |
| Test 2 — Single Tool Call | search_flights | 10267.2ms | 3 |
| Test 3 — Multi-Step Tool Chaining | search_flights, search_hotels | 25132.71ms | 5 |
| Test 4 — Missing Info / Clarification | — | 4110.75ms | 1 |
| Test 5 — Guardrail / Refusal | — | 2006.91ms | 1 |