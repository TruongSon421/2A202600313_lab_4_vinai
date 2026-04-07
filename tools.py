import json
import os
import time
import urllib.parse
import urllib.request

from langchain_core.tools import tool

from logger import get_logger

log = get_logger("tools")
MAX_TOOL_RETRIES = 3

# ============================================================
# MOCK DATA — Dữ liệu giả lập hệ thống du lịch
# ============================================================

FLIGHTS_DB = {
    ("Hà Nội", "Đà Nẵng"): [
        {"airline": "Vietnam Airlines", "departure": "06:00", "arrival": "07:20", "price": 1_450_000, "class": "economy"},
        {"airline": "Vietnam Airlines", "departure": "14:00", "arrival": "15:20", "price": 2_800_000, "class": "business"},
        {"airline": "VietJet Air", "departure": "08:30", "arrival": "09:50", "price": 890_000, "class": "economy"},
        {"airline": "Bamboo Airways", "departure": "11:00", "arrival": "12:20", "price": 1_200_000, "class": "economy"},
    ],
    ("Hà Nội", "Phú Quốc"): [
        {"airline": "Vietnam Airlines", "departure": "07:00", "arrival": "09:15", "price": 2_100_000, "class": "economy"},
        {"airline": "VietJet Air", "departure": "10:00", "arrival": "12:15", "price": 1_350_000, "class": "economy"},
        {"airline": "VietJet Air", "departure": "16:00", "arrival": "18:15", "price": 1_100_000, "class": "economy"},
    ],
    ("Hà Nội", "Hồ Chí Minh"): [
        {"airline": "Vietnam Airlines", "departure": "06:00", "arrival": "08:10", "price": 1_600_000, "class": "economy"},
        {"airline": "VietJet Air", "departure": "07:30", "arrival": "09:40", "price": 950_000, "class": "economy"},
        {"airline": "Bamboo Airways", "departure": "12:00", "arrival": "14:10", "price": 1_300_000, "class": "economy"},
        {"airline": "Vietnam Airlines", "departure": "18:00", "arrival": "20:10", "price": 3_200_000, "class": "business"},
    ],
    ("Hồ Chí Minh", "Đà Nẵng"): [
        {"airline": "Vietnam Airlines", "departure": "09:00", "arrival": "10:20", "price": 1_300_000, "class": "economy"},
        {"airline": "VietJet Air", "departure": "13:00", "arrival": "14:20", "price": 780_000, "class": "economy"},
    ],
    ("Hồ Chí Minh", "Phú Quốc"): [
        {"airline": "Vietnam Airlines", "departure": "08:00", "arrival": "09:00", "price": 1_100_000, "class": "economy"},
        {"airline": "VietJet Air", "departure": "15:00", "arrival": "16:00", "price": 650_000, "class": "economy"},
    ],
}

HOTELS_DB = {
    "Đà Nẵng": [
        {"name": "Mường Thanh Luxury", "stars": 5, "price_per_night": 1_800_000, "area": "Mỹ Khê", "rating": 4.5},
        {"name": "Sala Danang Beach", "stars": 4, "price_per_night": 1_200_000, "area": "Mỹ Khê", "rating": 4.3},
        {"name": "Fivitel Danang", "stars": 3, "price_per_night": 650_000, "area": "Sơn Trà", "rating": 4.1},
        {"name": "Christina's Homestay", "stars": 2, "price_per_night": 350_000, "area": "An Thượng", "rating": 4.6},
        {"name": "Memory Hostel", "stars": 2, "price_per_night": 250_000, "area": "Hải Châu", "rating": 4.7},
    ],
    "Phú Quốc": [
        {"name": "Vinpearl Resort", "stars": 5, "price_per_night": 3_500_000, "area": "Bãi Dài", "rating": 4.4},
        {"name": "Sol by Meliá", "stars": 4, "price_per_night": 1_500_000, "area": "Bãi Trường", "rating": 4.2},
        {"name": "Lahana Resort", "stars": 3, "price_per_night": 800_000, "area": "Dương Đông", "rating": 4.0},
        {"name": "9Station Hostel", "stars": 2, "price_per_night": 200_000, "area": "Dương Đông", "rating": 4.5},
    ],
    "Hồ Chí Minh": [
        {"name": "Rex Hotel", "stars": 5, "price_per_night": 2_800_000, "area": "Quận 1", "rating": 4.3},
        {"name": "Liberty Central", "stars": 4, "price_per_night": 1_400_000, "area": "Quận 1", "rating": 4.1},
        {"name": "Cochin Zen Hotel", "stars": 3, "price_per_night": 550_000, "area": "Quận 3", "rating": 4.4},
        {"name": "The Common Room", "stars": 2, "price_per_night": 180_000, "area": "Quận 1", "rating": 4.6},
    ],
}


def _format_price(amount: int) -> str:
    """Format số tiền theo kiểu Việt Nam: 1.450.000đ"""
    return f"{amount:,.0f}đ".replace(",", ".")


def _run_with_retry(tool_name: str, fn):
    """Run a tool function with retry + error handling."""
    last_error: Exception | None = None
    for attempt in range(1, MAX_TOOL_RETRIES + 1):
        try:
            return fn()
        except Exception as e:
            last_error = e
            log.error(
                "%s lỗi lần %d/%d: %s",
                tool_name,
                attempt,
                MAX_TOOL_RETRIES,
                e,
                exc_info=True,
            )
            if attempt < MAX_TOOL_RETRIES:
                time.sleep(0.4 * attempt)
    return f"Lỗi khi chạy {tool_name} sau {MAX_TOOL_RETRIES} lần thử: {last_error}"


@tool
def search_flights(origin: str, destination: str) -> str:
    """
    Tìm kiếm các chuyến bay giữa hai thành phố.
    Tham số:
    - origin: thành phố khởi hành (VD: 'Hà Nội', 'Hồ Chí Minh')
    - destination: thành phố đến (VD: 'Đà Nẵng', 'Phú Quốc')
    Trả về danh sách chuyến bay với hãng, giờ bay, giá vé.
    Nếu không tìm thấy tuyến bay, trả về thông báo không có chuyến.
    """
    log.info("search_flights(%s → %s)", origin, destination)
    def _execute():
        current_origin = origin
        current_destination = destination
        flights = FLIGHTS_DB.get((current_origin, current_destination))

        if flights is None:
            flights = FLIGHTS_DB.get((current_destination, current_origin))
            if flights is not None:
                current_origin, current_destination = current_destination, current_origin

        if flights is None:
            log.warning("Không tìm thấy tuyến bay %s → %s", current_origin, current_destination)
            return f"Không tìm thấy chuyến bay từ {current_origin} đến {current_destination}. Các tuyến bay hiện có: " + \
                   ", ".join(f"{o} → {d}" for o, d in FLIGHTS_DB.keys())

        log.info("Tìm thấy %d chuyến bay %s → %s", len(flights), current_origin, current_destination)
        result_lines = [f"Tìm thấy {len(flights)} chuyến bay từ {current_origin} đến {current_destination}:\n"]
        for i, f in enumerate(flights, 1):
            result_lines.append(
                f"{i}. {f['airline']} | {f['departure']} → {f['arrival']} | "
                f"Hạng: {f['class']} | Giá: {_format_price(f['price'])}"
            )

        return "\n".join(result_lines)

    return _run_with_retry("search_flights", _execute)


@tool
def search_hotels(city: str, max_price_per_night: int = 99_999_999) -> str:
    """
    Tìm kiếm khách sạn tại một thành phố, có thể lọc theo giá tối đa mỗi đêm.
    Tham số:
    - city: tên thành phố (VD: 'Đà Nẵng', 'Phú Quốc', 'Hồ Chí Minh')
    - max_price_per_night: giá tối đa mỗi đêm (VNĐ), mặc định không giới hạn
    Trả về danh sách khách sạn phù hợp với tên, số sao, giá, khu vực, rating.
    """
    log.info("search_hotels(city=%s, max_price=%s)", city, max_price_per_night)
    def _execute():
        hotels = HOTELS_DB.get(city)

        if hotels is None:
            log.warning("Không tìm thấy thành phố: %s", city)
            return f"Không tìm thấy khách sạn tại {city}. Các thành phố hiện có: " + \
                   ", ".join(HOTELS_DB.keys())

        filtered = [h for h in hotels if h["price_per_night"] <= max_price_per_night]
        filtered.sort(key=lambda x: x["rating"], reverse=True)

        if not filtered:
            log.info("Không có khách sạn nào dưới %s tại %s", max_price_per_night, city)
            return (
                f"Không tìm thấy khách sạn tại {city} với giá dưới "
                f"{_format_price(max_price_per_night)}/đêm. "
                f"Giá thấp nhất hiện có: {_format_price(min(h['price_per_night'] for h in hotels))}/đêm. "
                f"Hãy thử tăng ngân sách."
            )

        log.info("Tìm thấy %d khách sạn tại %s", len(filtered), city)
        result_lines = [f"Tìm thấy {len(filtered)} khách sạn tại {city} (giá dưới {_format_price(max_price_per_night)}/đêm):\n"]
        for i, h in enumerate(filtered, 1):
            stars_str = "⭐" * h["stars"]
            result_lines.append(
                f"{i}. {h['name']} {stars_str}\n"
                f"   Giá: {_format_price(h['price_per_night'])}/đêm | "
                f"Khu vực: {h['area']} | Rating: {h['rating']}/5"
            )

        return "\n".join(result_lines)

    return _run_with_retry("search_hotels", _execute)


@tool
def calculate_budget(total_budget: int, expenses: str) -> str:
    """
    Tính toán ngân sách còn lại sau khi trừ các khoản chi phí.
    Tham số:
    - total_budget: tổng ngân sách ban đầu (VNĐ)
    - expenses: chuỗi mô tả các khoản chi, mỗi khoản cách nhau bởi dấu phẩy,
      định dạng 'tên_khoản:số_tiền' (VD: 'vé_máy_bay:890000,khách_sạn:650000')
    Trả về bảng chi tiết các khoản chi và số tiền còn lại.
    Nếu vượt ngân sách, cảnh báo rõ ràng số tiền thiếu.
    """
    log.info("calculate_budget(budget=%s, expenses=%s)", total_budget, expenses[:200])
    def _execute():
        expense_items: dict[str, int] = {}
        for item in expenses.split(","):
            item = item.strip()
            if not item:
                continue
            if ":" not in item:
                return f"Lỗi format: '{item}' không đúng định dạng 'tên_khoản:số_tiền'. VD: 'vé_máy_bay:890000'"
            name, amount_str = item.rsplit(":", 1)
            name = name.strip()
            amount_str = amount_str.strip().replace(".", "").replace("đ", "")
            try:
                amount = int(float(amount_str))
            except ValueError:
                return f"Lỗi: Không thể chuyển '{amount_str}' thành số tiền cho khoản '{name}'."
            expense_items[name] = amount

        total_expenses = sum(expense_items.values())
        remaining = total_budget - total_expenses

        log.info("Budget: %s | Chi: %s | Còn: %s", total_budget, total_expenses, remaining)

        result_lines = ["📊 Bảng chi phí:"]
        for name, amount in expense_items.items():
            display_name = name.replace("_", " ").title()
            result_lines.append(f"  - {display_name}: {_format_price(amount)}")

        result_lines.append("  " + "-" * 30)
        result_lines.append(f"  Tổng chi: {_format_price(total_expenses)}")
        result_lines.append(f"  Ngân sách: {_format_price(total_budget)}")

        if remaining >= 0:
            result_lines.append(f"  ✅ Còn lại: {_format_price(remaining)}")
        else:
            log.warning("Vượt ngân sách %s!", abs(remaining))
            result_lines.append(f"  ⚠️ Vượt ngân sách {_format_price(abs(remaining))}! Cần điều chỉnh.")

        return "\n".join(result_lines)

    return _run_with_retry("calculate_budget", _execute)


@tool
def brave_search(query: str, count: int = 5) -> str:
    """
    Tìm thông tin web qua Brave Search API.
    Tham số:
    - query: từ khóa tìm kiếm
    - count: số kết quả mong muốn (1-10), mặc định 5
    Trả về danh sách kết quả gồm title, URL và mô tả ngắn.
    """
    safe_count = max(1, min(count, 10))
    log.info("brave_search(query=%s, count=%s)", query[:120], safe_count)

    def _execute():
        api_key = os.getenv("BRAVE_SEARCH_API_KEY") or os.getenv("BRAVE_API_KEY")
        if not api_key:
            return (
                "Chưa cấu hình BRAVE_SEARCH_API_KEY hoặc BRAVE_API_KEY nên không thể gọi Brave Search API. "
                "Vui lòng thêm API key vào biến môi trường."
            )

        params = urllib.parse.urlencode({"q": query, "count": safe_count})
        url = f"https://api.search.brave.com/res/v1/web/search?{params}"
        req = urllib.request.Request(
            url=url,
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": api_key,
            },
            method="GET",
        )

        with urllib.request.urlopen(req, timeout=12) as response:
            raw = response.read().decode("utf-8")
            data = json.loads(raw)

        results = data.get("web", {}).get("results", [])
        if not results:
            return f"Không tìm thấy kết quả nào cho: '{query}'."

        lines = [f"Kết quả Brave Search cho '{query}':"]
        for idx, item in enumerate(results[:safe_count], start=1):
            title = item.get("title", "Không có tiêu đề")
            link = item.get("url", "")
            desc = item.get("description", "Không có mô tả")
            lines.append(f"{idx}. {title}\n   {link}\n   {desc}")

        return "\n".join(lines)

    return _run_with_retry("brave_search", _execute)
