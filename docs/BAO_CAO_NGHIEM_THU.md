# Báo cáo M0–M3

Ngày: 2026-11-30. Môi trường chạy: Linux, Python 3.13, không có API key, không có ảnh SketchUp thật.

## Tóm tắt trung thực

| Mức | Ý nghĩa |
|---|---|
| **Đã chạy** | chạy thật trong môi trường này, kết quả kiểm chứng được |
| **Mô phỏng** | chạy với stub/fixture; chứng minh luồng phần mềm, **không** chứng minh chất lượng ảnh hay hành vi API |
| **Chờ API thật** | chưa chạy; cần key và ảnh được phép gửi |

## Theo mốc

| Mốc | Hạng mục | Mức |
|---|---|---|
| M0 | Pilot CLI từ manifest (concept chữ, có ảnh, có ảnh nét, chỉnh concept; render chỉ concept vs thêm mẫu; hậu kỳ; ảnh vào/ra theo view; báo cáo đo) | **Đã chạy** + **Mô phỏng** (stub) |
| M0 | Đo hình học (≤1% đường chéo, ≥6 mốc, chi tiết dùng chung, đồng bộ màu, tiêu chí 5/6 và 3/3) | **Đã chạy** trên ảnh tổng hợp; **chờ API thật** cho ảnh render thật |
| M0 | Pilot live (`--live`) | **Chờ API thật** (cờ từ chối chạy khi thiếu key, đã test) |
| M1 | Schema SQLite, phiên bản brief/vật liệu/ánh sáng/thiết kế, lưu ảnh nguyên tử, trạng thái tác vụ, khôi phục khi mở lại | **Đã chạy** |
| M1 | Xử lý ảnh: kiểm tra định dạng từ bytes, EXIF, giữ tỷ lệ, padding + phục hồi khung, crop, overlay | **Đã chạy** |
| M1 | Test lỗi: upload hỏng, phản hồi chữ/bytes hỏng, rate limit + Retry-After, timeout không rõ, trùng tác vụ, mất phiên | **Đã chạy** (stub) |
| M1 | Adapter OpenAI text (Responses + Structured Outputs), OpenAI Image (generate/edit), Gemini (Interactions) | **Mô phỏng**: kiểm tra hợp đồng với SDK giả. Payload, tên model, kiểu phản hồi **chờ API thật** |
| M2 | UI Streamlit: brief, concept, camera, vật liệu, render, hậu kỳ, duyệt, xuất ZIP, lịch sử | **Đã chạy** (AppTest + khởi động server); ảnh là ảnh stub |
| M2 | Dự án 3 view, tạo lại một view, duyệt, xuất đúng ảnh, mở lại dự án và các bộ trước | **Đã chạy** (test tích hợp, stub) |
| M3 | README Windows, hướng dẫn xuất SketchUp, `.env.example`, `requirements.txt` ghim, dữ liệu demo, script `.bat` | **Đã làm**; các lệnh `.bat` chưa chạy trên Windows thật |
| M3 | Test live (`pytest -m live`) | Đã viết, **chưa chạy** |

## Kết quả test

* `pytest`: 66 passed, 1 skipped (test live, bật có chủ đích). Bộ test chặn mọi kết nối mạng và xoá key khỏi môi trường.
* Pilot offline trên demo (2 bộ × 3 view): hình học 6/6 ở cả bước render và hậu kỳ, cả hai bộ 3/3, đồng bộ màu đạt.
  **Con số này chỉ chứng minh pipeline và phép đo hoạt động**: stub giữ nguyên nét nên hình học đạt tự nhiên.

## Những gì còn phải kiểm chứng bằng API thật (checklist)

1. Tên model v4 (`gpt-image-2.5-flare`, `gpt-image-2.5-sunburst`, `gemini-nano-banana-2.1`, model text) có tồn tại và tài khoản có quyền không.
2. `responses.create` với `text.format` json_schema strict: kiểu tham số và `output_text` đúng với SDK đã ghim.
3. `images.edit` nhận nhiều ảnh (danh sách tuple) và giữ thứ tự; kích thước/`size` hợp lệ; kiểu phản hồi `b64_json`.
4. Gemini Interactions API: dạng `input`, `outputs[].type == "image"`, trường dữ liệu (base64 hay bytes).
5. Ánh xạ lỗi: tên lớp ngoại lệ thật của SDK cho 429/5xx/timeout, header `Retry-After`.
6. Chất lượng: hình học ≤1% đường chéo, 5/6 lượt đạt, ít nhất một bộ 3/3, đồng bộ vật liệu giữa các view, ánh sáng sau hậu kỳ.
   Nếu hụt, thử ảnh tô vùng vật liệu hoặc mask cùng camera (brief mục 5).
7. Thời gian và chi phí mỗi lượt (điền `prices_usd_per_image` trong manifest).
8. Ghim lại phiên bản thư viện sau lần chạy live đầu tiên.

## Review mã (Opus) và cách xử lý

Một lượt review độc lập trước khi bàn giao tìm ra các lỗi sau, đã sửa và có test hồi quy:
sửa bề mặt không gắn cờ render; đổi vật liệu/concept không vô hiệu mẫu cắt cũ; chạy lại tác vụ mất ngữ cảnh
(ảnh cha, lệnh chỉnh, lựa chọn dùng mẫu); ảnh hậu kỳ của nhóm ánh sáng khác lọt qua kiểm tra xuất; render dựng trên
ảnh nét cũ lọt qua "Keep anyway"; một kết nối SQLite dùng chung giữa các phiên trình duyệt (nay mỗi luồng một kết nối);
lỗi mất kết nối bị tự thử lại có thể tính phí hai lần (nay chuyển sang chờ quyết định); mốc hình học nằm trên cạnh thẳng
không phát hiện được trượt dọc cạnh (nay bị từ chối, phải chọn góc); test không còn đọc `.env` thật của người dùng.

Quyết định giữ nguyên, cần bạn xác nhận: khi bật "xuất render đã duyệt nếu hậu kỳ trượt" cho một view, bộ xuất sẽ dùng render
đó thay cho ảnh hậu kỳ cũ/stale. Lựa chọn này do bạn bật tường minh theo từng view và được ghi trong manifest (`step: render_fallback`).
