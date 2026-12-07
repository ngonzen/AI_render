# Render AI — Hướng dẫn cho người mới

Render AI giúp bạn biến **ảnh nét xuất từ SketchUp** thành **bộ ảnh phối cảnh nhất quán** (cùng vật liệu, cùng ánh sáng
ở mọi góc camera) bằng AI. Bạn chỉ cần làm theo 5 bước, mỗi bước có một nút chính ở thanh tối phía dưới.

> **Cách đọc tài liệu này.** Phần 1 đến 3 là cài đặt và chuẩn bị (làm một lần). Phần 4 là **ví dụ làm từ đầu đến cuối**
> với dự án mẫu *"Tiệm bánh mì Q1"*, đi theo thứ tự nút bạn sẽ bấm. Phần 5 trở đi là xử lý lỗi và tra cứu.
>
> **Về ảnh minh họa.** Ảnh chụp trong tài liệu được chạy ở **chế độ giả lập (OFFLINE)** nên ảnh concept, render, hậu kỳ
> chỉ là hình màu tím/đỏ để thử luồng. Khi bạn bật chế độ thật, AI sẽ tạo ảnh thật ở đúng các vị trí đó. Mọi nút,
> bảng và thông báo giống hệt.

## Mục lục
1. Cài đặt phần mềm
2. Nhập API key (bảng Cài đặt)
3. Chuẩn bị ảnh nét từ SketchUp
4. Ví dụ từng bước: dự án "Tiệm bánh mì Q1"
5. Khi nào ảnh bị gắn cờ "lỗi thời"
6. Lỗi thường gặp
7. Chi phí, dữ liệu, riêng tư
8. Thuật ngữ

---

## 1. Cài đặt phần mềm

Bạn cần file **`RenderAI-Setup.exe`** (bộ cài) hoặc **`RenderAI-portable.zip`** (giải nén là chạy). Hai file này nằm trong
mục *Artifacts* của lần build mới nhất ở tab *Actions* trên GitHub, hoặc ở *Releases* nếu đã có.

1. Bấm đúp `RenderAI-Setup.exe`. Không cần quyền admin, không cần cài Python.
2. Nếu Windows hiện **"Windows protected your PC"** (do file chưa có chữ ký số): bấm **More info**, rồi **Run anyway**.
3. Chọn *Tạo lối tắt trên Desktop* nếu muốn, bấm **Install**, rồi **Mở Render AI**.

Lần đầu mở, bạn sẽ thấy màn hình trống như dưới đây.

![Màn hình đầu tiên khi chưa có dự án](anh/01-man-hinh-dau.png){width=100%}

Các khu vực của cửa sổ:

| Khu vực | Việc nó làm |
|---|---|
| **Thanh trên cùng** | Logo, tên dự án đang mở (bấm để đổi dự án), nhãn **OFFLINE/LIVE**, nút **＋ Dự án**, nút **⚙ Cài đặt** |
| **Cột nút tròn bên trái** | 5 bước làm việc: ✦ Concept, ◎ Camera, ▣ Render, ☀ Hậu kỳ & duyệt, ⇪ Xuất. Rê chuột vào để xem tên và việc cần làm |
| **Vùng giữa (nền kẻ lưới)** | Ảnh và thẻ của bước hiện tại |
| **Panel bên phải** | Tab **Thuộc tính**: ô nhập của bước này. Tab **Tiến độ**: bước nào đã xong, việc tiếp theo là gì |
| **Thanh tối nổi phía dưới** | Gợi ý việc cần làm và **nút chính** của bước |

Nhãn **OFFLINE** (màu cam) nghĩa là app đang chạy giả lập, **không gọi AI thật và không tốn tiền**. Nhãn **LIVE** (màu xanh)
nghĩa là đang gọi AI thật và **có tính phí**.

---

## 2. Nhập API key (bảng Cài đặt)

Để AI thật chạy, app cần "chìa khóa" (API key) của hai nhà cung cấp:

* **OpenAI** (ChatGPT): đề xuất hướng thiết kế, tạo concept, render vật liệu.
* **Google Gemini**: hậu kỳ ánh sáng.

> **Lưu ý quan trọng.** Gói ChatGPT Plus/Pro dùng trên web **không phải** API key. API là dịch vụ riêng, tính tiền theo lượt
> dùng. Bạn cần tạo tài khoản và nạp tiền ở trang quản lý API của từng hãng (tìm "OpenAI API keys" và "Google AI Studio
> API key"), rồi tạo key. Key thường bắt đầu bằng `sk-` (OpenAI) và `AIza` (Google). **Không chia sẻ key cho người khác.**

Cách nhập:

1. Bấm nút **⚙** ở góc phải thanh trên cùng.
2. Dán key vào ô **OpenAI (ChatGPT)** và **Google Gemini**. Bấm biểu tượng 👁 để hiện/ẩn khi cần kiểm tra.
3. Giữ nguyên tên các model (đã điền sẵn) hoặc đổi nếu nhà cung cấp báo "không tìm thấy model".
4. Tick **Gọi API thật (có tính phí)** khi sẵn sàng chạy thật. Bỏ tick = chạy giả lập.
5. Bấm **Lưu cài đặt**. Nhãn góc phải đổi từ OFFLINE sang LIVE.

![Bảng Cài đặt: nhập API key, model, chế độ chạy](anh/02-cai-dat.png){width=60%}

Chỉ khi **có đủ hai key và đã tick "Gọi API thật"** app mới chạy LIVE. Thiếu một trong ba thì app tự quay về giả lập và
hiện dòng cảnh báo vàng trong bảng.

Key được lưu trong hồ sơ Windows của bạn tại `%APPDATA%\RenderAI\settings.env` và chỉ dùng để gọi đúng nhà cung cấp của nó.
Dữ liệu dự án nằm ở `%APPDATA%\RenderAI\data` (đổi được trong bảng Cài đặt, mục *Thư mục dữ liệu*).

> **Mẹo cho người mới:** cứ làm hết một vòng ở chế độ OFFLINE trước để quen các nút. Chỉ bật LIVE khi đã có ảnh nét thật.

---

## 3. Chuẩn bị ảnh nét từ SketchUp

Chất lượng ảnh nét quyết định phối cảnh và hình học của mọi ảnh sau đó. Tóm tắt (bản đầy đủ ở
`docs/huong-dan-xuat-sketchup.md`):

1. **Chốt model**, lưu một bản có ngày, ví dụ `tiem-banh-mi_2026-12-07.skp`.
2. Mỗi camera là một **Scene** có tên rõ: `front`, `left`, `right`.
3. Style: **nền trắng, cạnh đen, không bóng đổ, không sương mù**. Vẫn nhìn rõ mép quầy, khung sắt, tường, bồn rửa.
4. `File > Export > 2D Graphic...`, chọn **PNG**, **cùng kích thước cho mọi scene** (khuyến nghị 2048 px cạnh dài), bật
   anti-aliasing, không nền trong suốt. Không crop sau khi xuất.
5. Đặt tên file theo tên view: `front.png`, `left.png`, `right.png`.

Bạn sẽ có 3 ảnh nét như ví dụ dưới đây (đây là ảnh mẫu trong thư mục `demo/bakery`). Quầy, hai cột khung sắt đỏ và hai bồn rửa
phải nhìn thấy rõ.

![Ảnh nét mẫu của góc front](anh/anh-net-front.png){width=60%}

> App **không** gửi file `.skp`. Chỉ ảnh nét, concept và mẫu vật liệu được gửi cho AI. Chỉ dùng ảnh bạn được phép chia sẻ.

---

## 4. Ví dụ từng bước: dự án "Tiệm bánh mì Q1"

Tình huống: bạn thiết kế mặt tiền một tiệm bánh mì, phong cách ấm, công nghiệp nhẹ, quầy gỗ sồi, khung thép sơn đỏ. Bạn
muốn một concept được duyệt, rồi 3 góc (front, left, right) cùng vật liệu và ánh sáng.

### Bước 0. Tạo dự án

Bấm **＋ Dự án** (góc phải trên), gõ tên `Tiệm bánh mì Q1`, bấm OK. Dự án mới hiện ở thanh trên. Panel bên phải đã mở sẵn ô **Brief**.

![Dự án mới: panel Brief bên phải đang trống](anh/03-du-an-moi.png){width=100%}

### Bước 1. Concept (✦)

**Mục tiêu:** có **một** concept đã duyệt làm "chuẩn" cho toàn bộ dự án.

**1a. Điền Brief rồi bấm Lưu brief.** Brief là mô tả ngắn của công trình. Ví dụ:

| Ô | Điền |
|---|---|
| Công trình | `tiệm bánh mì` |
| Không gian | `mặt tiền` |
| Phong cách | `ấm, công nghiệp nhẹ` |
| Ánh sáng | `nắng chiều` |
| Ngân sách | (bỏ trống được) |
| Màu | `#c0392b` (đỏ thương hiệu) |
| Vật liệu | `gỗ sồi, thép sơn đỏ` |
| Giữ | mỗi dòng một thứ AI **không được đổi**: `mép quầy`, `khung sắt đỏ C01-C02`, `tường A trắng`, `hai bồn rửa` |

Mỗi ô có **mũi tên ▾ xổ ra gợi ý phổ biến**: bấm chọn một gợi ý, hoặc **tự gõ tùy ý**. Ở ô **Màu** và **Vật liệu**, mỗi lần chọn
sẽ **thêm vào danh sách** (cách nhau bằng dấu phẩy) thay vì thay thế. Ô **Giữ** có thêm danh sách gợi ý để thêm từng dòng.

Ô **Giữ** rất quan trọng: AI sẽ được yêu cầu giữ nguyên các thứ này.

![Brief đã lưu. Mục Bảng vật liệu còn trống](anh/04-brief-da-luu.png){width=100%}

**1b. Lập Bảng vật liệu.** Trong panel, mục **Bảng vật liệu**, bấm **＋ Sửa bảng vật liệu**. Mỗi dòng gồm **mã vùng** và **vật liệu**.
Mã vùng là tên bạn tự đặt cho từng bộ phận (và sẽ dùng lại ở bước Camera). Ví dụ:

| Mã vùng | Vật liệu |
|---|---|
| `COUNTER` | `oak` (gỗ sồi) |
| `C01` | `red steel` |
| `C02` | `red steel` |
| `A` | `white plaster` |
| `SINK1` | `stainless` |

Bấm **＋ Dòng** để thêm dòng, **− Xoá dòng chọn** để bớt, rồi **Lưu**.

![Hộp thoại Bảng vật liệu](anh/05-bang-vat-lieu.png){width=60%}

> Phải lưu Bảng vật liệu **trước khi duyệt concept**. Sau này nếu bạn sửa bảng, concept đã duyệt sẽ bị gắn cờ lỗi thời
> (xem phần 5).

**1c. (Tùy chọn) Ảnh tham chiếu.** Mục **Tham chiếu**: chọn vai trò (*Ảnh nét SketchUp*, *Mẫu vật liệu* hoặc *Ảnh phong cách*),
bấm **＋ Thêm ảnh tham chiếu**, chọn một hoặc nhiều ảnh. Ví dụ thêm ảnh mẫu vân gỗ sồi với vai trò *Mẫu vật liệu*.

**1d. Đề xuất hướng thiết kế.** Ở thanh tối phía dưới bấm **✨ Đề xuất 3 hướng**. AI đọc brief và đưa ra 3 hướng (tên, ý tưởng,
bảng màu, ánh sáng, vật liệu). Bạn cũng có thể tự thêm hướng bằng **＋ Thêm hướng thủ công** trong panel, hoặc bấm **Sửa ý tưởng**
trên thẻ để chỉnh lại câu mô tả.

![3 hướng thiết kế AI đề xuất](anh/06-huong-thiet-ke.png){width=100%}

**1e. Chọn hướng và tạo concept.** Tick **1 đến 3 hướng** bạn muốn thử. Nút ở thanh dưới đổi thành **🎨 Tạo concept (2 ảnh)**
cho biết sẽ tạo bao nhiêu ảnh (mỗi ảnh tốn tiền ở chế độ LIVE). Bấm nút đó.

![Chọn 2 hướng, nút Tạo concept hiện "2 ảnh"](anh/07-chon-huong.png){width=100%}

**1f. Duyệt một concept.** Mỗi concept là một thẻ có ảnh, nhãn trạng thái và hàng nút:

| Nút | Ý nghĩa |
|---|---|
| **Duyệt** | Chọn concept này làm chuẩn. **Chỉ một concept** được duyệt tại một thời điểm |
| **Loại** | Bỏ concept này |
| **✏ Sửa bằng AI** | Gõ yêu cầu (vd `đổi quầy sang gỗ óc chó`), AI tạo một bản sửa |
| **Chạy lại** | Hiện khi tạo ảnh bị lỗi |

Nhãn xanh **Đã xong** nghĩa là AI đã tạo xong ảnh; nhãn **Chờ duyệt** nghĩa là chưa duyệt.

![Hai concept vừa tạo, đang chờ duyệt](anh/08-concept.png){width=100%}

Bấm **Duyệt** ở concept bạn chọn. Thẻ đổi thành **✓ Đã duyệt**. Rê chuột vào nút ✦ bên trái sẽ thấy "Concept · xong", và thẻ trong tab **Tiến độ** có dấu ✓.

![Concept 1 đã duyệt](anh/09-concept-da-duyet.png){width=100%}

> Có sẵn concept từ nguồn khác? Dùng **＋ Nhập ảnh concept** trong panel (mục *Khác*).

### Bước 2. Camera (◎)

**Mục tiêu:** đưa 3 ảnh nét vào app và khai báo từng bộ phận để AI biết "đây là quầy gỗ, đây là khung sắt".

Màn hình ban đầu còn trống. Thanh tối dưới có nút **＋ Thêm góc**.

![Bước Camera khi chưa có góc](anh/10-camera-trong.png){width=100%}

**2a. Thêm góc.** Bấm **＋ Thêm góc** và điền:

| Ô | Ví dụ | Ý nghĩa |
|---|---|---|
| Ảnh nét | `front.png` | Ảnh nét xuất từ SketchUp |
| Tên góc | `front` | Tên view (tự điền theo tên file) |
| Nhóm sáng | `shopfront` | Các góc **cùng nhóm sẽ dùng chung một cấu hình ánh sáng** ở bước Hậu kỳ. Mặt tiền ngoài trời chung một nhóm; nội thất để nhóm khác |
| Góc chính ★ | tick cho `front` | Góc **render trước**; mẫu vật liệu cắt từ nó giữ cho các góc khác đồng bộ. Chọn góc thấy rõ nhất các vật liệu cần duyệt |
| Đệm khung vuông 1024 | không tick | Chỉ tick nếu cần ảnh vuông. App tự khôi phục khung gốc khi xuất |

![Hộp thoại Thêm góc camera](anh/11-them-goc.png){width=60%}

Lặp lại cho `left` và `right` (không tick Góc chính). Mỗi góc là một thẻ; thẻ có viền tím là góc đang chọn, panel bên phải
hiển thị chi tiết của nó.

![Đã có 3 góc, góc front đang được chọn](anh/12-camera-3-goc.png){width=100%}

**2b. Khai báo bề mặt cho từng góc.** Chọn góc (bấm **Chọn** trên thẻ), trong panel mục **Bề mặt** bấm **＋ Sửa bảng bề mặt**.
Mỗi dòng là một bộ phận nhìn thấy trong ảnh:

| Cột | Ví dụ (góc front) | Ý nghĩa |
|---|---|---|
| Mã | `COUNTER` | Trùng mã ở Bảng vật liệu |
| Tên | `Counter` | Tên gọi cho dễ nhớ |
| Vật liệu | `oak` | Vật liệu của bộ phận này |
| Màu, Hoàn thiện | `#c0392b`, `matte` | Tùy chọn |
| Hiển thị | `clear` | `clear` = thấy rõ, `partial` = thấy một phần, `out` = nằm ngoài khung |
| x0, y0, x1, y1 | `0.15 0.55 0.6 0.78` | Khung chữ nhật quanh bộ phận, tính theo **tỉ lệ 0 đến 1** của ảnh (góc trên trái là 0,0) |
| Chung | `x` | Gõ `x` nếu bộ phận **xuất hiện ở nhiều góc** (sẽ phải duyệt đồng nhất ở bước Hậu kỳ) |

Ví dụ góc front có 6 dòng: `A` (tường), `COUNTER`, `C01`, `C02`, `SINK1`, `SINK2`. Quầy, tường, C01, C02 đánh dấu *Chung*
vì chúng cũng thấy ở `left` và `right`.

![Hộp thoại Bề mặt của góc front](anh/13-be-mat.png){width=100%}

Bấm **Lưu**. Thẻ góc hiện nhãn "6 bề mặt". Làm tương tự cho `left` và `right`.

![Camera xong: 3 góc, mỗi góc 6 bề mặt](anh/14-camera-be-mat.png){width=100%}

**Các thao tác khác trong panel của góc:** *Xuất góc này* (bỏ tick nếu không muốn xuất góc đó), *Nhóm sáng* (đổi nhóm),
*Thay ảnh nét* (khi bạn xuất lại ảnh), *Phiên bản thiết kế* (xem phần 5).

### Bước 3. Render (▣)

**Mục tiêu:** AI áp vật liệu của concept đã duyệt lên từng ảnh nét, **giữ đúng hình học**.

Hình bên phải là concept đã duyệt, kèm bảng chọn "Dùng mẫu cắt từ góc chính" và danh sách *Mẫu vật liệu*. Thanh dưới gợi ý
"Render góc chính trước".

![Bước Render trước khi chạy](anh/15-render-truoc.png){width=100%}

Quy trình đúng thứ tự:

1. Bấm **Render góc này** ở cột `front` (góc chính). Đợi xong.
2. Xem ảnh. Hài lòng thì **Duyệt**; chưa ưng thì **Loại** rồi render lại.
3. Với góc chính đã duyệt, bấm **✂ Cắt mẫu vật liệu**. App cắt các mẫu (quầy gỗ, thép đỏ...) từ ảnh đã duyệt để dùng cho góc còn lại.
4. Bấm **▶ Render tất cả (left, right)** ở thanh dưới, hoặc **Render góc này** từng góc. Các góc phụ sẽ dùng mẫu vừa cắt
   (bỏ tick trong panel nếu không muốn dùng mẫu cho góc nào).
5. **Duyệt** từng ảnh render.

![Render góc chính xong, chờ duyệt rồi cắt mẫu](anh/16-render-goc-chinh.png){width=100%}

![Đã cắt mẫu vật liệu từ góc chính: panel hiển thị 6 mẫu](anh/17-cat-mau.png){width=100%}

![Cả 3 góc đã render và duyệt](anh/18-render-xong.png){width=100%}

**Kiểm tra hình học bằng nút Nét.** Ở góc phải trên của vùng giữa có công tắc **Ảnh | Nét**. Chọn **Nét** để phủ nét gốc
của SketchUp (màu đỏ) lên ảnh render. Nếu nét khớp với cạnh trong ảnh thì AI giữ đúng phối cảnh; nếu lệch nhiều, hãy
**Loại** và render lại.

![Chế độ Nét: nét gốc phủ lên render](anh/19-chong-net.png){width=100%}

> Mẫu cho vùng bị che: nếu một vật liệu không hiện trong góc chính, dùng **＋ Thêm mẫu rời (vùng bị che)** trong panel để thêm ảnh mẫu đã duyệt cho mã bề mặt đó.

### Bước 4. Hậu kỳ & duyệt (☀)

**Mục tiêu:** đưa các góc về cùng một ánh sáng, rồi duyệt cả bộ.

**4a. Lưu ánh sáng cho nhóm.** Panel có mục **Ánh sáng · shopfront**. Điền 4 ô: *Giờ* (`17:00`), *Tông* (`warm`),
*Hướng* (`from left`), *Trời* (`nắng`). Bấm **Lưu**. Cả 3 góc cùng nhóm `shopfront` sẽ dùng cấu hình này.

![Chưa hậu kỳ: cần lưu ánh sáng rồi bấm Hậu kỳ](anh/20-hau-ky-truoc.png){width=100%}

**4b. Hậu kỳ.** Bấm **Hậu kỳ 3 ảnh** (trong panel). Mỗi ảnh render đã duyệt thành một ảnh hậu kỳ. Nếu có ảnh lỗi,
bấm **Chạy lại** ngay trên thẻ.

![Hậu kỳ xong 3 ảnh](anh/21-hau-ky-xong.png){width=100%}

Dưới mỗi cột có ô tick **Dự phòng: xuất render nếu hậu kỳ lỗi**: nếu hậu kỳ của góc đó lỗi hoặc bị loại, bộ xuất sẽ dùng ảnh
render gốc thay vào.

**4c. Duyệt từng ảnh hậu kỳ** bằng nút **Duyệt**.

**4d. Duyệt chung.** Mục **Duyệt chung** liệt kê các chi tiết bạn đánh dấu *Chung* (`A`, `C01`, `C02`, `COUNTER`). Nhìn cạnh nhau
các góc và tick **"… đồng nhất"** cho từng chi tiết khi thấy màu và vật liệu giống nhau ở mọi góc. Tick hết thì nút
**✓ Duyệt cả bộ** ở thanh dưới sáng lên, bấm nó.

![Tick từng chi tiết đồng nhất, rồi Duyệt cả bộ](anh/22-duyet-chung.png){width=100%}

### Bước 5. Xuất (⇪)

Bước này chỉ cho xuất khi **mọi thứ đủ và đã duyệt**. Nếu chưa, khung đỏ liệt kê từng mục còn thiếu và chỉ đường về bước
cần sửa, ví dụ *"Góc 'left' chưa có render đã duyệt → tab Render"*.

![Sẵn sàng xuất: khung xanh "Bộ ảnh đã đầy đủ và đã duyệt"](anh/23-xuat-san-sang.png){width=100%}

Đặt **Tên** bộ ảnh trong panel (vd `tiem-banh-mi-v1`), bấm **📦 Xuất ZIP**. Bộ xuất hiện trong **Lịch sử xuất**. Bấm **⬇ Lưu ZIP**
để chọn nơi lưu file `.zip` (gồm ảnh cuối của từng góc và file manifest mô tả phiên bản, vật liệu, ánh sáng).

**Tạo lại** dựng lại đúng ZIP đó từ các ảnh đã dùng lần xuất ấy, hữu ích khi bạn lỡ xóa file.

![Đã xuất: bộ nằm trong Lịch sử](anh/24-xuat-xong.png){width=100%}

**Chúc mừng, bạn đã đi hết một vòng.**

---

## 5. Khi nào ảnh bị gắn cờ "lỗi thời"

App luôn đảm bảo các ảnh trong bộ **khớp nhau**. Khi bạn đổi một đầu vào, những ảnh phụ thuộc vào nó bị gắn nhãn cam
**⚠ lỗi thời** và **không thể duyệt hoặc xuất** cho đến khi bạn xử lý.

| Bạn đổi | Ảnh bị gắn cờ |
|---|---|
| Concept đã duyệt | Mọi render và ảnh hậu kỳ |
| Bảng vật liệu | Concept đã duyệt, mọi render và hậu kỳ |
| Cấu hình ánh sáng của một nhóm | Ảnh hậu kỳ của nhóm đó |
| Thay ảnh nét của một góc | Góc đó: render, hậu kỳ, và các góc dùng mẫu cắt từ nó |
| Thay mẫu vật liệu | Các render dùng mẫu đó (và hậu kỳ của chúng) |
| Tạo **phiên bản thiết kế mới** (model SketchUp đổi) | Toàn bộ bộ cũ; các góc phải nhập lại ảnh nét |

Cách xử lý, chọn một:

* **Chạy lại / Render lại** để tạo ảnh mới khớp đầu vào mới (nên dùng).
* **Giữ**: bạn quyết định giữ ảnh cũ dù đầu vào đã đổi (nút chỉ hiện trên ảnh bị lỗi thời).

**Khi model SketchUp thay đổi:** bước Camera, mở mục **Phiên bản thiết kế**, bấm **＋ Tạo phiên bản mới**, gõ mã (vd `v2`), rồi nhập
lại ảnh nét cho từng góc. Bộ ảnh cũ vẫn được giữ trong lịch sử.

---

## 6. Lỗi thường gặp

| Thấy gì | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Nhãn vẫn là **OFFLINE** dù đã nhập key | Chưa tick *Gọi API thật*, hoặc thiếu một trong hai key | Mở ⚙, kiểm tra cả hai key và ô tick, **Lưu cài đặt** |
| Ảnh chỉ là hình màu phẳng | Đang chạy giả lập | Bật LIVE (phần 2) |
| Thông báo đỏ "Lưu bảng vật liệu trước khi duyệt concept" | Chưa có Bảng vật liệu | Bước Concept, panel, **Sửa bảng vật liệu**, lưu |
| Nút **Tạo concept** mờ | Chưa chọn hướng, hoặc chọn quá 3 | Tick 1 đến 3 hướng |
| Nút **Đề xuất 3 hướng** mờ | Chưa lưu Brief | Điền và **Lưu brief** |
| Nút **Render tất cả** mờ | Chưa duyệt concept, concept lỗi thời, hoặc không còn góc nào cần render | Xem dòng gợi ý ở thanh dưới |
| Nút **Hậu kỳ** mờ | Chưa lưu ánh sáng, hoặc chưa có render đã duyệt cho nhóm đó | Lưu ánh sáng; duyệt render ở bước 3 |
| **Duyệt cả bộ** mờ | Còn chi tiết chung chưa tick "đồng nhất" | Tick đủ ở mục Duyệt chung |
| Bước Xuất báo khung đỏ | Còn thiếu mục duyệt | Đọc từng dòng, làm theo mũi tên "→" |
| Thông báo đỏ của AI (hết hạn mức, sai key, model không tồn tại) | Vấn đề ở tài khoản API | Kiểm tra key, số dư, tên model trong ⚙; bấm **Chạy lại** |
| Tác vụ ở trạng thái **Chưa rõ kết quả** hoặc **Bị gián đoạn** (khung cam đầu trang) | Mất mạng hoặc đóng app giữa lúc AI đang chạy | Chọn **Chạy lại** (có thể bị tính phí lần nữa) hoặc **Bỏ** |
| Cửa sổ "đang bận" | App đang chờ AI, mỗi lần chỉ chạy một việc | Đợi xong; việc dài có thể mất vài phút |

> Khi gặp lỗi, đọc kỹ dòng thông báo đỏ trước: app dịch sẵn sang tiếng Việt và thường nói rõ cần làm gì. Nếu vẫn chưa rõ, chụp
> màn hình gửi người hỗ trợ.

---

## 7. Chi phí, dữ liệu, riêng tư

* **Chi phí:** mỗi ảnh concept, render, hậu kỳ ở chế độ LIVE đều tính tiền theo bảng giá của OpenAI/Google. Nút
  **Tạo concept (N ảnh)** cho biết trước số ảnh. Render lại, sửa bằng AI, hậu kỳ lại đều tính tiền thêm. Hãy đặt hạn mức chi
  tiêu trên trang tài khoản API của từng hãng.
* **Gửi đi những gì:** ảnh nét, concept, mẫu vật liệu, và mô tả brief. File `.skp` không bao giờ được gửi.
* **Lưu ở đâu:** toàn bộ dự án và ảnh nằm trên máy bạn tại `%APPDATA%\RenderAI\data`. Sao lưu thư mục này để giữ dự án.
  Cài đặt và key nằm ở `%APPDATA%\RenderAI\settings.env`. Xóa file này để xóa key khỏi máy.
* **Mở lại app:** dữ liệu, các bộ đã xuất và lịch sử vẫn còn.
* **Trạng thái kiểm chứng:** phần mềm và luồng làm việc đã được kiểm tra bằng giả lập. **Chế độ LIVE (gọi AI thật) chưa được
  kiểm chứng đầy đủ**, nên tên model mặc định có thể cần chỉnh theo tài khoản của bạn (⚙ Cài đặt). Hãy thử với một dự án
  nhỏ (1 hướng, 1 góc) để kiểm tra chi phí và kết quả trước khi chạy cả bộ.

---

## 8. Thuật ngữ

| Từ | Nghĩa |
|---|---|
| **Brief** | Bản mô tả ngắn công trình: loại công trình, phong cách, vật liệu, thứ phải giữ |
| **Hướng thiết kế** | Một phương án ý tưởng (tên, bảng màu, vật liệu, ánh sáng) do AI hoặc bạn đề xuất |
| **Concept** | Ảnh minh họa một hướng thiết kế; concept **đã duyệt** là chuẩn cho cả dự án |
| **Ảnh nét** | Ảnh đường nét xuất từ SketchUp, nền trắng, cạnh đen |
| **Góc / View** | Một camera (Scene) của model: `front`, `left`, `right`... |
| **Góc chính ★** | Góc render trước; mẫu cắt từ nó giữ đồng bộ vật liệu cho các góc khác |
| **Bề mặt / Mã vùng** | Một bộ phận nhìn thấy trong ảnh (quầy, khung, tường...), có mã như `COUNTER`, `C01` |
| **Nhóm sáng** | Tập các góc dùng chung một cấu hình ánh sáng khi hậu kỳ |
| **Mẫu vật liệu** | Mảnh ảnh cắt từ render đã duyệt, để các góc khác dùng đúng vật liệu đó |
| **Hậu kỳ** | Bước chỉnh ánh sáng, tông màu đồng nhất cho các góc cùng nhóm (do Gemini làm) |
| **Duyệt chung** | Bạn xác nhận các chi tiết dùng chung giống nhau ở mọi góc |
| **Lỗi thời (stale)** | Ảnh không còn khớp đầu vào hiện tại, cần chạy lại hoặc quyết định giữ |
| **Phiên bản thiết kế** | Một lần "chốt" model SketchUp; model đổi thì tạo phiên bản mới |
| **LIVE / OFFLINE** | Gọi AI thật (tính phí) / giả lập (miễn phí, ảnh giả) |
| **API key** | Chìa khóa để app gọi dịch vụ AI, mua riêng từ OpenAI và Google |
