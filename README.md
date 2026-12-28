# Render AI

Web app chạy cục bộ trên Windows cho người thiết kế kiến trúc: tạo và duyệt một concept, áp vật liệu lên
các ảnh nét SketchUp của cùng một thiết kế, hậu kỳ theo nhóm ánh sáng và xuất bộ phối cảnh nhất quán
(ZIP + manifest). Python 3.11+, Streamlit, SQLite, Pillow, OpenAI SDK, Google GenAI SDK, Pytest.

> **Trạng thái:** phần mềm và toàn bộ test offline đã chạy. **Chưa kiểm chứng với API thật và ảnh SketchUp thật.**
> Xem [docs/BAO_CAO_NGHIEM_THU.md](docs/BAO_CAO_NGHIEM_THU.md) để biết cái gì đã chạy, cái gì mô phỏng, cái gì đang chờ.

## App Windows (khuyên dùng)

**Người mới:** đọc [docs/huong-dan/huong-dan-su-dung.md](docs/huong-dan/huong-dan-su-dung.md) (cài đặt, nhập API key, ví dụ
từng bước có ảnh minh họa).

Tải **RenderAI-Setup.exe** ở tab *Actions* → lần build mới nhất của workflow *Build Windows app* → mục
*Artifacts* (`RenderAI-windows`), hoặc ở *Releases* khi có tag `v*`. Chạy file cài, không cần quyền admin,
không cần cài Python. Bản *portable* (`RenderAI-portable.zip`) giải nén là chạy được `RenderAI.exe`.

* **⚙ Cài đặt** (góc phải trên): nhập OpenAI (ChatGPT) key, Gemini key, tên model, bật *Gọi API thật*.
  Lưu ở `%APPDATA%\RenderAI\settings.env`; dữ liệu dự án ở `%APPDATA%\RenderAI\data` (đổi được trong Cài đặt).
* Thanh tròn bên trái: 5 bước Concept → Camera → Render → Hậu kỳ & duyệt → Xuất. Panel phải: thuộc tính của
  bước; thanh tối phía dưới: việc tiếp theo và nút chính.
* Chạy từ mã nguồn: `install.bat` rồi `run_desktop.bat` (hoặc `python -m render_ai.desktop`).
  Bản web cũ vẫn chạy bằng `run_app.bat`.

## Cài đặt từ mã nguồn (Windows)

**Nhanh:** giải nén bộ cài (hoặc clone repo), bấm đúp `install.bat`. Script tìm Python 3.11+ (thiếu thì đề nghị
cài bằng winget), tạo `.venv`, cài thư viện, tạo `.env` từ `.env.example` và lối tắt **Render AI** trên Desktop.
Chạy lại an toàn: bước đã xong được bỏ qua, `.env` cũ giữ nguyên.

**Thủ công:**

```bat
git clone https://github.com/ngonzen/AI_render.git
cd AI_render
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Mở `.env` và điền `OPENAI_API_KEY`, `GEMINI_API_KEY` khi muốn chạy thật. Key chỉ được đọc trên máy bạn,
`.env` và thư mục `data/` đã nằm trong `.gitignore`. Không điền key thì app chạy ở **chế độ offline** (stub),
sidebar hiện cảnh báo vàng và ảnh kết quả chỉ là ảnh giả để thử luồng.

## Chạy

| Việc | Lệnh |
|---|---|
| Chạy app | `run_app.bat` hoặc `streamlit run app.py` |
| Test offline (không cần key, không dùng mạng) | `run_tests.bat` hoặc `pytest` |
| Pilot offline trên dữ liệu demo | `run_pilot_demo.bat` |
| Test live (tốn tiền, có chủ đích) | `set RENDER_AI_LIVE_TESTS=1` + hai key, rồi `pytest -m live -s` |

Chế độ live của app cần đồng thời `RENDER_AI_LIVE=1` và cả hai key. Thiếu một trong ba thì app dùng stub.

## Luồng làm việc trong app

1. **Brief & concept**: nhập brief, thêm ảnh tham chiếu (gán vai trò: `sketch`, `material-sample`, `style`),
   xin 3 hướng từ AI (hoặc nhập tay), chọn 1 đến 3 hướng, xem số lượt tạo, tạo ảnh. Sửa ảnh, so sánh cạnh nhau,
   nhập concept có sẵn, nhập bảng vật liệu, **duyệt một concept**.
2. **Cameras**: nhập ảnh nét từng camera của cùng một lần chốt model ([cách xuất](docs/huong-dan-xuat-sketchup.md)),
   đặt tên, chọn view chính và nhóm ánh sáng, đánh dấu bề mặt (mã, vật liệu, vùng, mức nhìn thấy). Model SketchUp đổi
   thì tạo *phiên bản thiết kế mới*.
3. **Material render**: render view chính, duyệt, cắt mẫu vật liệu, rồi render các view còn lại (có/không dùng mẫu).
   Có lớp nét gốc bán trong suốt để kiểm tra camera. Chạy lại riêng từng view.
4. **Post & review**: cấu hình ánh sáng theo nhóm, hậu kỳ bằng Gemini, duyệt, duyệt chung các chi tiết dùng chung.
5. **Export & history**: ZIP chỉ xuất được khi đủ view, đúng phiên bản, đã duyệt chung, không còn cờ cần rà soát.
   Lịch sử các bộ đã xuất có thể tải lại hoặc dựng lại đúng bộ đó.

### Khi nào một ảnh bị gắn cờ "stale"

| Thay đổi | Bị gắn cờ |
|---|---|
| Đổi concept đã duyệt | mọi render và ảnh hậu kỳ |
| Đổi bảng vật liệu | concept đã duyệt, mọi render và ảnh hậu kỳ |
| Đổi cấu hình ánh sáng của một nhóm | ảnh hậu kỳ của nhóm đó |
| Thay ảnh nét của một view | view đó, render và hậu kỳ của view, các view dùng mẫu cắt từ view đó |
| Thay mẫu vật liệu | các render dùng mẫu đó (và hậu kỳ của chúng) |
| Tạo phiên bản thiết kế mới | toàn bộ bộ cũ; các view mới phải nhập lại ảnh nét |

Ảnh stale không duyệt được và chặn xuất ZIP; chọn *Chạy lại* hoặc *Keep anyway* (quyết định rõ ràng của bạn).

### Lỗi và khôi phục

* Thiếu key, ảnh hỏng, phản hồi chỉ có chữ hoặc bytes hỏng: tác vụ ghi `failed`, **không** có ảnh nào được lưu.
* Rate limit / lỗi 5xx: tự thử lại có backoff, tôn trọng `Retry-After`; hết lượt thì `failed`.
* Timeout không rõ kết quả, hoặc đóng app giữa chừng: tác vụ ở trạng thái `uncertain` / `interrupted`, hiện ở sidebar,
  **bạn quyết định** chạy lại hay bỏ (chạy lại có thể bị tính phí lần nữa). Trong lúc chờ, bấm lại cùng nút không tạo tác vụ trùng.
* Mở lại app: dữ liệu, các bộ trước đó và lịch sử vẫn còn trong `data/`.

## Pilot thật (M0)

1. Xuất 3 ảnh nét (front, left, right) theo [hướng dẫn](docs/huong-dan-xuat-sketchup.md), chỉ dùng ảnh bạn được phép gửi cho OpenAI/Google.
2. Sao chép `demo/bakery/manifest.json`, sửa đường dẫn ảnh, vùng (`regions`) và mốc hình học (`landmarks`: ít nhất 6 mốc mỗi view,
   toạ độ pixel trong ảnh gốc). Điền `prices_usd_per_image` nếu muốn tính chi phí.
3. Điền key vào `.env`, đặt `RENDER_AI_LIVE=1`, rồi:
   `python -m render_ai.pilot --manifest my\manifest.json --out pilot_out --live`
4. Đọc `pilot_out\report.md` (JSON ở `report.json`; ảnh vào/ra theo từng view trong `pilot_out\setN\<view>\`).

Nếu thiếu `--live` hoặc thiếu key, pilot chạy bằng stub và báo cáo ghi rõ *PENDING LIVE VERIFICATION*.
Hình học được đo trong khung ảnh gốc: mỗi mốc lệch tối đa 1% đường chéo ảnh, tối thiểu 6 mốc mỗi view.
Nếu không đạt, thử thêm ảnh tô vùng vật liệu hoặc mask cùng camera rồi chạy lại.

## Cấu hình

Tất cả qua biến môi trường (xem `.env.example`): model (`RENDER_AI_TEXT_MODEL`, `RENDER_AI_CONCEPT_MODEL`,
`RENDER_AI_RENDER_MODEL`, `RENDER_AI_POST_MODEL`), `RENDER_AI_DATA_DIR`, `RENDER_AI_TIMEOUT_S`, `RENDER_AI_MAX_RETRIES`,
giới hạn ảnh. Tên model mặc định lấy từ Render AI Implementation Plan v4 và **chưa được xác nhận bằng API thật**.
`requirements.txt` ghim phiên bản đã dùng để test offline; ghim lại sau lần chạy live đầu tiên.

## Cấu trúc

```
app.py                 giao diện Streamlit tiếng Việt (chỉ gọi pipeline)
render_ai/ui_text.py   nhãn tiếng Việt, dịch thông báo, tiến độ và gợi ý bước tiếp theo
render_ai/pipeline.py  điều phối, duyệt, cờ stale, điều kiện xuất, ZIP
render_ai/store.py     SQLite + kho ảnh local (ghi file nguyên tử trước khi ghi bản ghi)
render_ai/images.py    đọc/chuẩn hóa ảnh, padding có phép biến đổi, crop, overlay, PNG
render_ai/providers/   OpenAI text, OpenAI image, Gemini image, stub offline
render_ai/geometry.py  đo hình học và đồng bộ, tiêu chí nghiệm thu
render_ai/pilot.py     pilot CLI
render_ai/config.py    model, key, timeout, giới hạn
tests/                 test offline (stub SDK, fixture); tests/test_live.py chỉ chạy khi bật
demo/bakery/           dữ liệu demo tổng hợp (không phải ảnh SketchUp thật)
```

Plugin SketchUp (xuất scene sang app): [hướng dẫn](docs/huong-dan-xuat-sketchup.md).

Ngoài phạm vi MVP: mở rộng Rayonz, nhập trực tiếp `.skp`, nhiều người dùng.
