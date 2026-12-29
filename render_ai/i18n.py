"""UI language (vi/en). Source strings are Vietnamese; English is applied by phrase replacement at display time.

`tr(text)` replaces every known Vietnamese phrase inside `text` (longest phrase first, whole words only), so it also
works on strings assembled from fragments, e.g. "Đã render " + n + " góc." -> "Rendered 3 views.".
Unknown text is returned unchanged. Pure Python (no Qt), unit-tested.
"""
from __future__ import annotations

import re

_lang = "vi"
LANGUAGES = {"vi": "Tiếng Việt", "en": "English"}


def set_language(lang: str) -> None:
    global _lang
    _lang = lang if lang in LANGUAGES else "vi"


def language() -> str:
    return _lang


# Vietnamese phrase -> English. Keep fragments that are concatenated with data (numbers, names) as separate keys.
EN: dict[str, str] = {
    # --- update
    "Kiểm tra cập nhật": "Check for updates", "Có bản mới": "Update available", "Cập nhật": "Update",
    "Để sau": "Later", "Đóng": "Close", "Đang tải bản mới": "Downloading the update",
    "Bạn đang dùng bản mới nhất.": "You have the latest version.",
    "Đang kiểm tra, đợi một chút.": "Still checking, please wait.", "Không chạy được bộ cài.": "Could not run the installer.",
    # --- edit a render with words
    "✏ Sửa bằng lời": "✏ Edit with words", "Sửa bằng lời": "Edit with words",
    "Yêu cầu sửa (VD: bỏ chậu cây)": "Change to make (e.g. remove the plant pot)", "Cả ảnh": "Whole image",
    "Vùng sửa": "Area to change",
    # --- style presets, references, export finishing
    "Địa Trung Hải": "Mediterranean", "vintage retro": "vintage retro", "cổ điển": "classic",
    "Bỏ ảnh tham chiếu": "Remove reference image", "Đã bỏ ảnh tham chiếu.": "Reference image removed.",
    "Hoàn thiện ảnh": "Finishing", "Phóng to": "Upscale", "Độ sáng": "Brightness", "Tương phản": "Contrast",
    "Bão hoà": "Saturation", "Làm nét": "Sharpen",
    "Áp dụng khi xuất ZIP, ngay trên máy. Phóng to không thêm chi tiết mới.": "Applied on ZIP export, on this computer. Upscaling adds no new detail.",
    # --- SketchUp import and view sync
    "⇩  Nhập từ SketchUp": "⇩  Import from SketchUp", "Nhập từ SketchUp": "Import from SketchUp",
    "Nhập mọi scene đã xuất bằng plugin": "Import every scene exported by the plugin",
    "Lưu plugin (.rbz)": "Save plugin (.rbz)", "Lưu plugin SketchUp": "Save SketchUp plugin",
    "Cài trong SketchUp: Extensions > Extension Manager > Install Extension": "Install in SketchUp: Extensions > Extension Manager > Install Extension",
    "Đã lưu plugin. Cài bằng Extension Manager của SketchUp.": "Plugin saved. Install it with SketchUp's Extension Manager.",
    "Đã nhập: ": "Imported: ", " góc mới, ": " new views, ", " thay ảnh, ": " replaced, ", " không đổi.": " unchanged.",
    " Không có trong bản xuất: ": " Not in the export: ",
    " Chưa duyệt góc chính nên góc này chưa đồng bộ.": " The main view is not approved, so this view is not synced.",
    "Đồng bộ theo góc chính": "Sync with the main view", "Chọn manifest.json…": "Choose manifest.json…",
    "Bản xuất SketchUp": "SketchUp export", "Góc chính ★": "Main view ★",
    "Áp dụng cho góc mới; góc đã có giữ nhóm cũ": "For new views; existing views keep their group",
    "để trống nếu mô hình không đổi": "leave empty if the model is unchanged", "Phiên bản mới": "New version",
    "Chọn ít nhất một scene.": "Select at least one scene.", "giữ": "keep",
    "Góc chính phải nằm trong các scene được chọn.": "The main view must be one of the selected scenes.",
    # --- steps, tabs, statuses (ui_text)
    "Brief & concept": "Brief & concept", "Hậu kỳ & duyệt": "Post & review", "Hậu kỳ": "Post", "Xuất ZIP": "Export ZIP",
    "Xuất": "Export", "Xuất góc này": "Export this view", "Đang chờ": "Queued", "Đang chạy": "Running",
    "Đã xong": "Done", "Đã nhập": "Imported", "Lỗi": "Error", "Chưa rõ kết quả": "Outcome unknown",
    "Bị gián đoạn": "Interrupted", "Đã bỏ": "Abandoned", "Chờ duyệt": "Pending review", "Đã duyệt": "Approved",
    "Đã loại": "Rejected", "Đề xuất hướng": "Suggest directions", "Ảnh nét SketchUp": "SketchUp line art",
    "Mẫu vật liệu": "Material sample", "Ảnh phong cách": "Style image", "một phần": "partial",
    "ngoài khung": "out of frame", "thủ công": "manual", "nhập": "imported", "rõ": "clear",
    "Lưu brief.": "Save the brief.", "Đề xuất hướng thiết kế hoặc nhập concept.": "Suggest design directions or import a concept.",
    "Chọn 1–3 hướng, bấm 'Tạo concept'.": "Pick 1–3 directions, then click 'Create concept'.",
    "Lưu bảng vật liệu.": "Save the material table.", "Bảng vật liệu đã đổi: duyệt lại concept.": "Material table changed: approve the concept again.",
    "Duyệt một concept.": "Approve a concept.", "Thêm ảnh nét các góc camera.": "Add line art for the camera views.",
    "Chọn một góc chính ★.": "Pick a main view ★.", "Chọn ít nhất một góc để xuất.": "Pick at least one view to export.",
    "Nhập lại ảnh nét cho góc còn thiếu.": "Re-import line art for the views missing it.",
    "Khai báo bề mặt từng góc.": "Declare the surfaces of each view.", "Duyệt concept trước.": "Approve a concept first.",
    "Render, duyệt góc chính '": "Render and approve the main view '", "' rồi cắt mẫu.": "', then crop samples.",
    "Render, duyệt: ": "Render and approve: ", "Đủ render đã duyệt.": "All renders approved.", "Đã duyệt đủ.": "All approved.",
    "Bước trước: ": "Previous step: ", "Bấm 'Xuất ZIP'.": "Click 'Export ZIP'.", "Chưa đủ điều kiện xuất.": "Not ready to export yet.",
    "xong": "done", " → tab ": " → tab ",
    # --- main window
    "Thuộc tính": "Properties", "Tiến độ": "Progress", "Ảnh": "Image", "Nét": "Line",
    "Chồng ảnh nét lên render để kiểm tra camera": "Overlay the line art on the render to check the camera",
    "＋ Dự án mới": "＋ New project", "＋ Dự án": "＋ Project", "Dự án mới": "New project",
    "Tên dự án (VD: Tiệm bánh mì Q1)": "Project name (e.g. Bakery Q1)", "Chưa có dự án": "No project yet",
    "Tạo dự án đầu tiên": "Create your first project",
    "Brief, concept → ảnh nét camera → render → hậu kỳ, duyệt → xuất ZIP": "Brief, concept → camera line art → render → post, review → export ZIP",
    "Đổi phiên bản thiết kế ở bước Camera": "Change the design version in the Camera step",
    "Cài đặt: API key, model": "Settings: API keys, models", "Bước trước": "Previous step", "Bước sau": "Next step",
    "Thu nhỏ ảnh": "Zoom out", "Phóng to ảnh": "Zoom in", "Đang tạo": "Creating", "Đã tạo '": "Created '",
    "Đang bận, đợi việc hiện tại xong rồi thử lại.": "Busy: wait for the current job to finish, then try again.",
    "Đợi việc hiện tại xong rồi mới đổi cài đặt.": "Wait for the current job to finish before changing settings.",
    "Đã lưu cài đặt.": "Settings saved.", " Đang chạy giả lập (chưa bật API thật hoặc thiếu key).": " Running in simulation (live API off or a key is missing).",
    "Đang gọi API thật, có tính phí": "Calling the real API (billed)", "Giả lập, không gọi API. Mở ⚙ Cài đặt.": "Simulation, no API calls. Open ⚙ Settings.",
    "·  thiết kế ": "·  design ", " góc": " views", " tác vụ chưa rõ kết quả. Chạy lại có thể tính phí lần nữa.": " jobs with unknown outcome. Re-running may be billed again.",
    "Chạy lại": "Re-run", "Bỏ": "Drop", "Đang chạy lại": "Re-running", "Đang bỏ": "Dropping", "Đã chạy lại.": "Re-run done.",
    "Đã bỏ tác vụ.": "Job dropped.", "Bước này xong. Tiếp: ": "This step is done. Next: ", "✓ Đã xuất bộ ảnh": "✓ Image set exported",
    "Không thể xuất:\n": "Cannot export:\n", "Dữ liệu không hợp lệ: ": "Invalid data: ", "Lỗi: ": "Error: ",
    # --- concept page
    "Hướng thiết kế": "Design directions", "Chưa có hướng. Lưu brief rồi bấm 'Đề xuất 3 hướng' ở thanh dưới.": "No directions yet. Save the brief, then click 'Suggest 3 directions' on the bottom bar.",
    "Chưa có concept.": "No concept yet.", "Concept nhập": "Imported concept", "✏ Sửa bằng AI": "✏ Edit with AI",
    " (bản sửa)": " (edited)", "Sửa ý tưởng": "Edit idea", "Ý tưởng": "Idea", "Sửa bằng AI": "Edit with AI",
    "Yêu cầu sửa (VD: đổi quầy sang gỗ óc chó)": "Change request (e.g. switch the counter to walnut)",
    "Đã lưu ý tưởng.": "Idea saved.", "Đã tạo bản sửa.": "Edit created.", "Đang lưu": "Saving", "Đang sửa": "Editing",
    "Công trình": "Building type", "Không gian": "Space", "Phong cách": "Style", "Ánh sáng": "Lighting", "Ngân sách": "Budget",
    "tiệm bánh mì": "bakery", "mặt tiền": "facade", "ấm, công nghiệp nhẹ": "warm, light industrial", "nắng chiều": "afternoon sun",
    "không bắt buộc": "optional", "Màu": "Colors", "gỗ sồi, thép đỏ": "oak, red steel", "Vật liệu": "Materials",
    "Giữ nguyên, mỗi dòng một ý": "Keep unchanged, one item per line", "＋ Thêm gợi ý…": "＋ Add suggestion…", "Giữ": "Keep",
    " · chưa lưu": " · unsaved", "Đã lưu brief.": "Brief saved.", "Lưu brief": "Save brief", "Bảng vật liệu": "Material table",
    "Sửa bảng vật liệu": "Edit material table", "Cần trước khi duyệt concept; đổi bảng làm concept đã duyệt lỗi thời": "Required before approving a concept; changing the table makes an approved concept stale",
    "Tham chiếu (": "References (", "Thêm ảnh tham chiếu": "Add reference images", "Khác": "Other", "Thêm hướng thủ công": "Add a direction manually",
    "Nhập ảnh concept": "Import concept image", "Ràng buộc: ": "Constraints: ", "Ảnh tham chiếu": "Reference images",
    "Đã lưu bảng vật liệu.": "Material table saved.", "Đang thêm ảnh": "Adding images", "Đã thêm ": "Added ", " ảnh.": " images.",
    "Đang thêm": "Adding", "Đã thêm hướng.": "Direction added.", "Đang nhập": "Importing", "Đã nhập concept.": "Concept imported.",
    "Ảnh concept": "Concept images", "Chọn 1–3 hướng ở trên": "Pick 1–3 directions above", "Tối đa 3 hướng": "Max 3 directions",
    "✨  Đề xuất 3 hướng": "✨  Suggest 3 directions", "Đang hỏi mô hình văn bản": "Asking the text model", "Đã có hướng thiết kế mới.": "New design directions ready.",
    "Lưu brief trước": "Save the brief first", "🎨  Tạo concept (": "🎨  Create concept (", "🎨  Tạo concept": "🎨  Create concept", " ảnh)": " images)",
    "Đang tạo ": "Creating ", " ảnh concept": " concept images", "Đã tạo concept.": "Concept created.", "Loại": "Reject",
    "Đang duyệt": "Approving", "Đã duyệt.": "Approved.", "Đang loại": "Rejecting", "Đã loại.": "Rejected.", "Duyệt": "Approve",
    "Bỏ cờ lỗi thời": "Clear stale flag", "Đã giữ ảnh.": "Image kept.", "✓ Đã duyệt": "✓ Approved",
    "Concept đã duyệt": "Approved concept", "Chưa duyệt concept": "No concept approved",
    # --- camera page
    "Góc camera": "Camera views", "Chưa có ảnh nét": "No line art yet", ":gray-badge[không xuất]": ":gray-badge[not exported]", " bề mặt]": " surfaces]",
    "Chưa có góc camera. Bấm '＋ Thêm góc' ở thanh dưới (xem docs/huong-dan-xuat-sketchup.md).": "No camera views. Click '＋ Add view' on the bottom bar (see docs/huong-dan-xuat-sketchup.md).",
    "Phiên bản thiết kế · ": "Design version · ", "Khi mô hình SketchUp đổi. Mọi góc phải nhập lại ảnh nét.": "When the SketchUp model changes. Every view must re-import its line art.",
    "Tạo phiên bản mới": "Create new version", "Phiên bản thiết kế mới": "New design version", "Mã phiên bản (VD: v2)": "Version code (e.g. v2)",
    "Đã tạo phiên bản ": "Created version ", "Góc: ": "View: ", "Góc chính": "Main view", "Góc phụ": "Secondary view", "nhóm sáng ": "light group ",
    "sáng: ": "light: ", "Nhóm sáng": "Light group", "Lưu": "Save", "Đã đổi nhóm sáng.": "Light group changed.", "Thay ảnh nét": "Replace line art",
    "Ảnh nét mới": "New line art", "Đang thay": "Replacing", "Đã thay ảnh nét.": "Line art replaced.", "Bề mặt": "Surfaces",
    "Sửa bảng bề mặt": "Edit surface table", "… và ": "… and ", " bề mặt khác": " more surfaces", "Đã lưu bề mặt.": "Surfaces saved.",
    "＋  Thêm góc": "＋  Add view", "Nhập ảnh nét SketchUp": "Import SketchUp line art", "Đã thêm góc '": "View added '",
    "Chọn": "Select", "Đang chọn": "Selecting",
    # --- render page
    "Duyệt một concept (bước Concept) trước khi render.": "Approve a concept (Concept step) before rendering.",
    "Chưa có góc camera. Thêm ở bước Camera.": "No camera views. Add them in the Camera step.", "Render góc này": "Render this view",
    "Chưa có render.": "No render yet.", "Đang render ": "Rendering ", "Đang render": "Rendering", "Đã render '": "Rendered '",
    "Đã render ": "Rendered ", " góc. ": " views. ", " góc.": " views.", " Bấm 'Chạy lại' ở thẻ lỗi.": " Click 'Re-run' on the failed card.",
    "Concept lỗi thời: ": "Stale concept: ", ". Duyệt lại ở bước Concept.": ". Approve it again in the Concept step.",
    "Dùng mẫu cắt từ góc chính": "Use samples cropped from the main view", "Mẫu vật liệu (": "Material samples (", " ★ (góc chính, không dùng)": " ★ (main view, not used)",
    "Khai báo bề mặt ở bước Camera trước": "Declare surfaces in the Camera step first", "Thêm mẫu rời (vùng bị che)": "Add loose sample (hidden area)",
    "Mẫu vật liệu rời": "Loose material sample", "Đã thêm mẫu.": "Sample added.", "Góc chính đang chờ duyệt: duyệt, cắt mẫu rồi render tiếp.": "Main view awaiting review: approve it, crop samples, then continue rendering.",
    "Render góc chính trước, duyệt, cắt mẫu rồi bấm lại.": "Render the main view first, approve it, crop samples, then click again.",
    "Chưa cắt mẫu từ góc chính.": "No samples cropped from the main view yet.", "Mọi góc đã có render đã duyệt.": "Every view has an approved render.",
    "▶  Render tất cả (": "▶  Render all (", "▶  Render tất cả": "▶  Render all", "✂ Cắt mẫu vật liệu": "✂ Crop material samples", "Đang cắt": "Cropping",
    "Đã cắt mẫu vật liệu.": "Material samples cropped.",
    # --- post page
    "Chưa có render đã duyệt.": "No approved render yet.", "Render gốc": "Original render", "Dự phòng: xuất render nếu hậu kỳ lỗi": "Fallback: export the render if post fails",
    "Ánh sáng · ": "Lighting · ", "Giờ": "Time", "Tông": "Tone", "Hướng": "Direction", "Trời": "Sky", "nắng": "sunny", "Đã lưu ánh sáng '": "Lighting saved '",
    "Hậu kỳ ": "Post ", " ảnh": " images", "Lưu ánh sáng trước": "Save lighting first", "Chưa có render duyệt": "No approved render", "Đang hậu kỳ": "Post-processing",
    "Đã hậu kỳ.": "Post-processing done.", "Duyệt chung": "Joint review", "Xác nhận chi tiết dùng chung đồng nhất giữa các góc:": "Confirm shared details are consistent across views:",
    "Không có chi tiết dùng chung (đánh dấu 'chung' ở bước Camera). Vẫn cần duyệt cả bộ.": "No shared details (mark 'shared' in the Camera step). The whole set still needs a joint review.",
    " đồng nhất": " consistent", "Còn ": "Still ", " chi tiết chưa xác nhận": " shared details unconfirmed", "✓  Duyệt cả bộ": "✓  Approve the whole set", "Đã duyệt cả bộ.": "Whole set approved.",
    # --- export page
    "Bộ ảnh đã đầy đủ và đã duyệt.": "The image set is complete and approved.", "Chưa thể xuất:\n": "Cannot export yet:\n", "Lịch sử xuất": "Export history",
    "Chưa có lần xuất nào.": "No exports yet.", " góc · ": " views · ", "⬇  Lưu ZIP": "⬇  Save ZIP", "Lưu ZIP": "Save ZIP", "Tạo lại": "Rebuild",
    "Dựng lại ZIP từ đúng các ảnh lần xuất này": "Rebuild the ZIP from exactly this export's images", "Đang dựng lại": "Rebuilding", "Đã dựng lại bộ xuất.": "Export rebuilt.",
    "Bộ ảnh": "Image set", "Tên bộ ảnh": "Set name", "Tên": "Name", "📦  Xuất ZIP": "📦  Export ZIP", "Còn mục chặn xuất": "Export blockers remain",
    "Đang xuất": "Exporting", "Đã xuất. Lưu ZIP ở Lịch sử.": "Exported. Save the ZIP from History.", "Đã lưu ": "Saved ", "Chưa có ảnh": "No image",
    "Ảnh (*.png *.jpg *.jpeg)": "Images (*.png *.jpg *.jpeg)",
    # --- dialogs
    "Cài đặt": "Settings", "Huỷ": "Cancel", "Lưu cài đặt": "Save settings",
    "API key được lưu trong hồ sơ Windows của bạn, chỉ dùng để gọi đúng nhà cung cấp.": "API keys are stored in your Windows profile and only used to call their own provider.",
    "Hiện / ẩn": "Show / hide", "Model đề xuất hướng": "Direction model", "Model concept": "Concept model", "Model render": "Render model", "Model hậu kỳ": "Post model",
    "Gọi API thật (có tính phí)": "Call the real API (billed)", "Chế độ": "Mode", "Tắt = chạy giả lập, không gọi API, để thử luồng.": "Off = simulation, no API calls, to try the flow.",
    "Chọn thư mục": "Choose folder", "Thư mục dữ liệu": "Data folder", " giây": " s", "Thử lại": "Retries", "Timeout": "Timeout",
    "Chạy thật cần đủ hai key (": "Live mode needs both keys (", "). Thiếu key thì app vẫn chạy giả lập.": "). Without them the app still runs in simulation.",
    "thiếu OpenAI key": "OpenAI key missing", "thiếu Gemini key": "Gemini key missing", "Ngôn ngữ": "Language", "Giao diện": "Theme", "Sáng": "Light", "Tối": "Dark", "Xoá dự án": "Delete project", "Xoá": "Delete",
    "Xoá dự án này?": "Delete this project?", "Đang xoá": "Deleting", "Đã xoá dự án.": "Project deleted.",
    "Xoá vĩnh viễn dự án '": "Permanently delete project '", "' cùng toàn bộ ảnh, render và lịch sử xuất? Không thể hoàn tác.": "' with all its images, renders and export history? This cannot be undone.",
    "Không xoá được: dự án còn tác vụ đang chạy hoặc chờ quyết định.": "Cannot delete: the project has jobs running or awaiting a decision.",
    "Mã vùng": "Region code", "Mã": "Code", "Hoàn thiện": "Finish", "Hiển thị": "Visibility", "Chung": "Shared", "＋ Dòng": "＋ Row", "− Xoá dòng chọn": "− Delete selected row",
    "Bề mặt · ": "Surfaces · ", "Hiển thị: clear = rõ, partial = một phần, out = ngoài khung. Khung x0..y1 theo tỉ lệ 0..1. Cột Chung: gõ x nếu chi tiết xuất hiện ở nhiều góc.": "Visibility: clear / partial / out (of frame). Box x0..y1 as 0..1 ratios. Shared column: type x if the detail appears in several views.",
    "x0, y0, x1, y1 phải là số từ 0 đến 1.": "x0, y0, x1, y1 must be numbers from 0 to 1.", "Hiển thị phải là clear, partial hoặc out: ": "Visibility must be clear, partial or out: ",
    "Thêm / thay góc camera": "Add / replace camera view", "Chọn ảnh nét SketchUp…": "Choose SketchUp line art…", "Ảnh nét": "Line art", "Tên góc": "View name",
    "Các góc cùng nhóm dùng chung ánh sáng khi hậu kỳ": "Views in the same group share lighting in post", "Góc chính ★ (render trước, cắt mẫu cho góc khác)": "Main view ★ (rendered first, samples cropped for the others)",
    "Đệm khung vuông 1024 (khung gốc được khôi phục sau)": "Pad to a 1024 square (the original frame is restored later)", "Thêm": "Add", "Cần chọn ảnh nét và nhập tên góc.": "Choose line art and enter a view name.",
    "Tên hướng": "Direction name", "Bảng màu": "Palette", "Cần đặt tên cho hướng thiết kế.": "The design direction needs a name.", "Thêm hướng": "Add direction", "có": "yes",
    # --- generic words (last: shorter)
     " bề mặt": " surfaces",
    # --- suggestions
    "quán cà phê": "coffee shop", "nhà hàng": "restaurant", "cửa hàng thời trang": "fashion store", "văn phòng": "office", "căn hộ": "apartment",
    "nhà phố": "townhouse", "biệt thự": "villa", "khách sạn": "hotel", "phòng khám": "clinic", "trường học": "school", "phòng khách": "living room",
    "phòng ngủ": "bedroom", "bếp": "kitchen", "phòng ăn": "dining room", "phòng tắm": "bathroom", "sảnh": "lobby", "quầy bar": "bar counter",
    "khu bán hàng": "sales floor", "sân vườn": "garden", "ban công": "balcony", "hành lang": "corridor", "hiện đại": "modern", "tối giản": "minimalist",
    "tân cổ điển": "neoclassical", "công nghiệp nhẹ": "light industrial", "nhiệt đới": "tropical", "đương đại sang trọng": "luxury contemporary",
    "nắng sáng": "morning sun", "hoàng hôn": "sunset", "ban đêm": "night", "trời nhiều mây": "overcast", "ánh sáng dịu": "soft light", "đèn vàng ấm": "warm lamps",
    "ánh sáng tự nhiên": "natural light", "tiết kiệm": "economy", "trung bình": "mid-range", "khá": "upper mid", "cao cấp": "premium",
    "Trắng": "White", "Đen": "Black", "Be": "Beige", "Xám": "Gray", "Đỏ": "Red", "Cam": "Orange", "Vàng": "Yellow", "Xanh lá": "Green", "Xanh dương": "Blue",
    "Nâu gỗ": "Wood brown", "Tím": "Purple", "gỗ sồi": "oak", "gỗ óc chó": "walnut", "gỗ tần bì": "ash wood", "thép sơn đỏ": "red-painted steel",
    "thép đen": "black steel", "kính": "glass", "bê tông trần": "exposed concrete", "gạch thẻ": "brick slips", "gạch men": "ceramic tile", "đá marble": "marble",
    "đá granite": "granite", "vữa trắng": "white plaster", "sơn trắng": "white paint", "vải": "fabric", "da": "leather", "mây tre": "rattan & bamboo",
    "mép quầy": "counter edge", "khung kết cấu": "structural frame", "tường chính": "main wall", "cửa chính": "main door", "cửa sổ": "windows",
    "bảng hiệu": "signage", "cầu thang": "stairs", "trần": "ceiling", "sàn": "floor", "bồn rửa": "sink", "đồ nội thất cố định": "fixed furniture",
}

for _vi, _en in [("Trắng", "White"), ("Đen", "Black"), ("Be", "Beige"), ("Xám", "Gray"), ("Đỏ", "Red"), ("Cam", "Orange"),
                 ("Vàng", "Yellow"), ("Xanh lá", "Green"), ("Xanh dương", "Blue"), ("Nâu gỗ", "Wood brown"), ("Tím", "Purple")]:
    EN[_vi + " #"] = _en + " #"  # colour suggestions "Trắng #ffffff"
EN["Hướng "] = "Direction "  # "Hướng 1: ..." direction cards

# Short or generic words only count when they are the WHOLE text of a label/item: inside longer user text
# ("Tiệm bánh mì góc phố") they must stay untouched. Lowercase keys and the words below move to EXACT.
_EXACT_CAPITALISED = {"Be", "Giữ", "Mã", "Bỏ", "Tên", "Loại", "Chọn", "Giờ", "Tông", "Hướng", "Trời", "Trắng", "Đen",
                      "Xám", "Đỏ", "Cam", "Vàng", "Tím", "Lỗi", "Ảnh", "Nét", "Khác", "Màu", "Chung", "Vật liệu", "Duyệt"}
EXACT: dict[str, str] = {k: EN.pop(k) for k in list(EN)
                         if (k[0].islower() and k == k.strip()) or k in _EXACT_CAPITALISED}

_rx: re.Pattern | None = None


# fragments that follow a count ("3 góc"): only match right after a digit, never inside user text
_AFTER_NUMBER = {" góc", " góc. ", " góc · ", " ảnh", " ảnh)", " ảnh.", " ảnh concept", " bề mặt", " bề mặt khác"}


def _compile() -> re.Pattern:
    keys = sorted(EN, key=len, reverse=True)
    parts = []
    for k in keys:
        p = re.escape(k)
        if k in _AFTER_NUMBER:
            p = r"(?<=\d)" + p
        elif k[0].isalnum():
            p = r"(?<!\w)" + p
        if k[-1].isalnum():
            p += r"(?!\w)"
        parts.append(p)
    return re.compile("|".join(parts))


def tr(text: str, exact: bool = True) -> str:
    """English text in English mode; the input unchanged in Vietnamese mode or when nothing matches.
    exact=False skips the whole-text-only words (use it for text that may carry user data, e.g. tooltips)."""
    global _rx
    if _lang != "en" or not text:
        return text
    if exact and text in EXACT:
        return EXACT[text]
    if _rx is None:
        _rx = _compile()
    return _rx.sub(lambda m: EN[m.group(0)], text)


__all__ = ["EN", "LANGUAGES", "language", "set_language", "tr"]
