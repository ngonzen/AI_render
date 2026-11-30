# Xuất ảnh nét từ SketchUp cho Render AI

Mục tiêu: mọi camera của **cùng một lần chốt model** cho ảnh nét sạch, cùng khung, cùng tỷ lệ. Ảnh nét của từng
camera quyết định phối cảnh và hình học của render, nên sai lệch ở bước này sẽ lan sang mọi bước sau.

## Trước khi xuất
1. Chốt model, lưu một bản có ngày (ví dụ `quan-banh-mi_2026-11-30.skp`). Mã phiên bản này nhập vào app dưới dạng
   *design version code*. Đổi model sau đó thì tạo phiên bản thiết kế mới trong app.
2. Tạo mỗi camera thành một **Scene** có tên rõ (`front`, `left`, `right`), cập nhật scene sau khi chỉnh camera.
3. Dùng cùng một góc nhìn (FOV) cho các scene của bộ. Không bật hiệu ứng "zoom extents" sau khi đã đặt camera.

## Cài đặt kiểu hiển thị (Styles)
* Nền trắng, **không** bóng đổ, **không** sương mù, tắt texture/màu vật liệu nếu muốn chỉ còn nét.
* Cạnh đen, độ dày vừa phải (2 đến 3 px trên ảnh 2000 px). Tắt đường *profile* quá dày, tắt đường phụ không cần.
* Hiện đủ các vật thể cần giữ đúng: mép quầy, khung sắt, tường, bồn rửa... Bản thân hình khối phải nhìn thấy rõ.

## Xuất ảnh
`File > Export > 2D Graphic...` chọn PNG (hoặc JPG chất lượng cao).
* Cùng kích thước cho mọi scene (khuyến nghị 2048 px cạnh dài). Bật anti-aliasing. Không nền trong suốt.
* Không crop thủ công sau khi xuất. Nếu cần khung vuông chuẩn, tick *Pad to a square canvas* trong app: app lưu phép
  biến đổi và phục hồi đúng khung xuất, không đoán.
* Đặt tên file theo tên view.

## Nhập vào app
Tab **Cameras**: chọn file, đặt tên view, đánh dấu view chính (chọn view thấy rõ nhất các vật liệu cần duyệt),
chọn nhóm ánh sáng (ví dụ nội thất chung một nhóm, ngoại thất một nhóm). Sau đó đánh dấu các bề mặt/vật thể quan trọng
trên từng view và mức nhìn thấy (`clear`, `partial`, `out`).

## Mốc hình học cho pilot
Với mỗi view chọn **ít nhất 6 mốc** (góc quầy, góc khung sắt C01-C02, góc tường A, góc hai bồn rửa), ghi toạ độ pixel
trong ảnh xuất gốc vào `landmarks` của manifest. Ít nhất ba chi tiết phải nhìn thấy từ hai góc để kiểm tra tính đồng bộ.

## Lưu ý về dữ liệu
Chỉ gửi ảnh bạn được phép chia sẻ với OpenAI và Google. App không gửi file `.skp`, chỉ gửi ảnh nét, concept và mẫu vật liệu.
