# SaleAI — tổng quan sản phẩm

**Một câu:** AI hiểu bạn muốn gì; hệ thống kiểm chứng điều đó có thật — đúng size theo bảng size của từng shop, đúng tổng tiền đến tay sau ship, kịp hạn giao, còn đúng biến thể — trước khi bạn bấm mua.

## Vấn đề
AI mua sắm hiện nay nói chuyện hay nhưng đoán ba thứ quyết định đơn hàng: size, tổng tiền đến tay, ngày nhận. Bộ lọc của sàn lọc theo giá niêm yết và tên size chung, không theo số đo của bạn so với bảng size riêng của shop, không giữ điều kiện khi bạn đổi ý.

## 3 điểm ăn tiền
1. Đổi yêu cầu bằng giọng nói giữa chừng, giữ nguyên ràng buộc cũ (delta intent).
2. So size theo bảng size từng shop, phân biệt số đo cơ thể và số đo áo.
3. Kiểm tra lại giá và tồn kho trước khi mở link chốt đơn.

## Tính năng P0 (bản nộp 03/12)
| # | Tính năng | Ghi chú |
|---|---|---|
| 1 | Voice/text nhiều lượt + transcript sửa được + chip điều kiện | faster-whisper, Qwen JSON schema |
| 2 | Hồ sơ lâu dài (số đo, form, khu vực, ngân sách mặc định) và hồ sơ tạm ("mua cho em tôi") | chỉ lưu khi người dùng bảo |
| 3 | Size theo bảng size từng shop, tồn kho đúng `màu × size`, nhãn `Chưa xác nhận độ vừa` | core/size, core/stock |
| 4 | Tổng tiền đến tay, hạn giao, cảnh báo `Có thể giao trễ` | core/total, core/delivery |
| 5 | Top ≤5 có lý do, xem mẫu bị loại, gợi ý nới điều kiện khi thiếu | core/rank |
| 6 | Re-check giá/tồn kho trước khi `Mở trên sàn` | adapter + `/recheck` |
| 7 | Xoá dữ liệu | `DELETE /shop/profile` |

P1/roadmap: tìm theo ảnh tham chiếu, dán link "có đáng mua không", đọc ảnh bảng size bằng PaddleOCR-VL, trọn bộ trong một ngân sách, nối API đối tác (affiliate/shop), mini app MoMo.

## Dữ liệu
Không sàn nào công khai API cho bên thứ ba lấy tồn kho theo biến thể, bảng size, ngày giao. Bản demo dùng **catalog hư cấu** (`data/catalog/`) qua lớp adapter; code kiểm chứng chạy thật trên dữ liệu đó. Lộ trình: adapter cho nguồn đối tác chính thức, không đổi lõi.

## Ca demo chủ đạo (hôm nay ghim `SALEAI_TODAY=2026-12-04`, thứ Sáu)
Hồ sơ: ngực 92, eo 78, vai 44, cao 172, nặng 65, form regular, TP.HCM, ngân sách mặc định 500.000đ.

1. Nói: *"Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai."* → intent: `ao_so_mi`, `phong_van`, `budget_max_vnd=500000`, hạn cuối 06/12. Màu chưa nói → AI gợi ý `trang` cho áo phỏng vấn và đánh dấu trong `inferred_fields` (chip "Trắng (gợi ý)").
2. Kết quả màu trắng: 3 mẫu đạt. "Xem mẫu bị loại":
   - **Mẫu A** — Sơ mi trắng Basic, Áo Đẹp Sài Gòn (HƯ CẤU): 459.000 + ship 55.000 = **514.000đ** → `budget` fail.
   - **Mẫu B** — Sơ mi trắng Slim, Xưởng Áo Mộc (HƯ CẤU): 449.000 + 30.000 = 479.000đ; bảng size áo L ngực 98, XL 104; cần ≥100 → XL; XL trắng hết → `stock` fail.
3. Nói: *"Đổi sang xanh nhạt, giữ mọi thứ khác."* → chỉ `color` đổi. Còn **2** mẫu:
   - Sơ mi Oxford xanh nhạt, Nhà May Gió (HƯ CẤU): 399.000 + 30.000 = **429.000đ**, size L (ngực áo 102), giao 05–06/12 → đạt hết.
   - Sơ mi Linen xanh nhạt, Tiệm Vải Lam (HƯ CẤU): 369.000 + 28.000 = 397.000đ, giao 06–08/12 → `Có thể giao trễ`.
4. Chọn mẫu Oxford → re-check: giá vẫn 399.000, size L còn 3 → `Mở trên sàn`.

## Chỉ số
1. Thời gian tới món đầu tiên đạt 100% điều kiện.
2. Tỷ lệ gợi ý vi phạm (sai size, vượt tổng tiền sau ship, trễ hạn) — mục tiêu 0 nhờ lọc cứng.
3. Độ chính xác intent/delta trên `eval/intent/cases.jsonl`.
