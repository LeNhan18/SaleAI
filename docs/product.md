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

## Điểm nhấn để thắng cuộc thi (ngoài P0, làm nếu còn thời gian — xem `docs/ROADMAP.md` Giai đoạn 2.5)
Ba tính năng rẻ để làm, không phá kiến trúc, đánh trúng "kiểm chứng trước khi gợi ý" và hệ sinh thái MoMo:

1. **"Soi sai của AI thường"** — trong kết quả, thêm khối tĩnh đối chiếu: câu một chatbot mua sắm thường sẽ trả lời (đoán size, quên ship) đặt cạnh câu SaleAI đã kiểm chứng cho đúng ca demo. Chỉ là UI + 1–2 câu minh họa viết sẵn, ghi rõ "ví dụ minh họa" — không bịa số thật, không đổi backend.
2. **Ưu đãi MoMo vào tổng tiền đến tay** — field mới `momo_voucher_vnd` (mock, optional) trên `Offer`/`RankedOffer`, trừ trực tiếp vào `total_vnd`; hiện dòng "– Voucher MoMo 20.000đ" trong thẻ kết quả. Nối thẳng use-case vào ví MoMo thay vì chỉ là app mua sắm chung.
3. **"Đã tránh N đơn sai"** — đếm số mẫu trong `rejected` (đã có sẵn trong response `/shop/search`), hiển thị như chỉ số niềm tin trên đầu màn kết quả (ví dụ "Đã tránh 2 đơn sai size/vượt ngân sách"), không cần đổi backend.

Không đưa vào "Xong khi" của P0 — là điểm cộng kể chuyện cho video/slide, không chặn nộp bài nếu thiếu thời gian.

## Điểm nhấn sáng tạo kỹ thuật (ngoài P0, xem thiết kế chi tiết ở `docs/ARCHITECTURE.md` mục 9)
Bốn hướng chứng minh chiều sâu kỹ thuật (khác với điểm nhấn kể chuyện ở trên), xếp theo độ rủi ro tăng dần. Tất cả đều có đường lùi an toàn — không hoạt động thì tự rơi về hành vi hiện tại, không làm hỏng ca demo:

1. **Constrained decoding cho LLM** — bắt vLLM sinh JSON đúng schema 100% (qua `guided_json`), bỏ cơ chế "đoán rồi validate rồi retry".
2. **Bộ test đối nghịch cho judge** — đo bằng số liệu thật tỷ lệ `judge.check` chặn được câu tóm tắt bị cho bịa số (size/tiền sai), biến tuyên bố "không bịa số" thành một con số đo được.
3. **So khớp ngữ nghĩa nhẹ (embedding local)** cho từ khóa/chất liệu trong `core/match.py` khi chuỗi không khớp tuyệt đối (ví dụ "công sở" ~ "business casual") — chỉ ảnh hưởng điểm xếp hạng/lý do gợi ý, không chạm lọc cứng (budget/size/stock/delivery vẫn chính xác tuyệt đối).
4. **PaddleOCR-VL đọc ảnh bảng size** → tự sinh `SizeChart` có cấu trúc (OCR + parse bảng), rủi ro thời gian cao nhất, chỉ làm nếu các giai đoạn trước xong sớm.

Việc của Codex trên `feat/backend-codex` — xem `docs/tasks/codex-backend.md` mục 10–13.

## Tốc độ xử lý giọng nói thời gian thực (ưu tiên cao — xem `docs/ARCHITECTURE.md` mục 9)
Từ lúc dừng nói tới lúc có transcript + intent phải nhanh nhất có thể, không đổi nguyên tắc "LLM chỉ hiểu ý định, core tính sự thật":
- **Tầng 0** (luôn làm, không rủi ro): chỉnh tham số faster-whisper (`int8`/`float16`, `beam_size=1`) và vLLM (`temperature=0`, giới hạn `max_tokens`) để xử lý nhanh hơn mà không đổi API.
- **Tầng 1** (tùy chọn, rủi ro thời gian cao nhất toàn roadmap): ghi/nhận audio theo đoạn gần thời gian thực qua `WS /shop/transcribe/stream` + tự chạy ngầm `/shop/intent` ngay khi hết câu (speculative), hiển thị kết quả ngay khi người dùng xác nhận — độ trễ cảm nhận gần như 0. Đường cũ (`POST /shop/transcribe`) luôn giữ nguyên làm phương án an toàn.

## Đối chiếu đề thi MoMo Tech Contest 2026 (techday.momo.vn/topic.html)
- Chủ đề: **Trợ lý AI → Trợ lý mua sắm** ("đại diện người dùng trong hành trình mua sắm trực tuyến"); đề định nghĩa trợ lý là sản phẩm "hiểu nhu cầu **và hành động thay người dùng**".
- Sản phẩm phải **dùng được trực tuyến**, giám khảo tự dùng thử không cần máy của đội, AI là lõi tạo giá trị. Chấm theo: **Sáng tạo · Chất lượng & mức độ hoàn thiện · Tiềm năng tác động** (Điều 18 Thể lệ).
- Hệ quả: giám khảo đến "lạnh", tự gõ câu của họ, trên điện thoại hoặc laptop. Trải nghiệm 30 giây đầu quyết định điểm "hoàn thiện". Các tính năng dưới đây xếp theo đúng ưu tiên đó.

## Trải nghiệm ưu tiên khi giám khảo tự dùng thử
Thứ tự = ưu tiên làm. Nhóm A là điều kiện để không mất điểm; B rẻ mà tăng cảm nhận rõ; C tăng điểm sáng tạo/tác động.

### A. Bắt buộc cho người dùng lần đầu
1. **Màn mở đầu 10 giây**: một dòng giới thiệu, 3 chip câu mẫu bấm là chạy (ca demo chủ đạo, đổi màu giữa chừng, mua cho người khác), voice orb và ô gõ chữ cạnh nhau. Không bắt vào `/profile` trước.
2. **Hỏi số đo ngay trong luồng**: chưa có hồ sơ → hỏi gọn 2 thứ (vòng ngực, form thích) ngay dưới kết quả, kèm "Bỏ qua" (khi đó size là `unverified`, đúng luật không đoán). Có nút "Lưu cho lần sau" — chỉ lưu khi bấm.
3. **Ngoài phạm vi thì nói rõ**: danh mục catalog chưa có (giày, điện thoại…) → "Bản demo hiện có áo sơ mi, áo thun, quần, váy của các shop hư cấu" + chip câu mẫu; không màn trắng, không câu lỗi kỹ thuật.
4. **Trạng thái chờ có chữ**: "Đang nghe… / Đang hiểu yêu cầu… / Đang kiểm tra 30 mẫu…" thay cho spinner trơn, để chờ 2–3 giây LLM vẫn thấy có tiến triển.

### B. Rẻ, tăng cảm nhận "trợ lý thật"
5. **Đọc to câu tóm tắt** bằng `speechSynthesis` của trình duyệt (giọng tiếng Việt nếu máy có), nút tắt/bật nhớ trong phiên. Biến luồng thành hội thoại giọng nói hai chiều, không tốn server.
6. **Chữ hiện ngay khi đang nói** bằng Web Speech API (Chrome, Edge, Safari) làm lớp hiển thị tức thì; faster-whisper ở backend vẫn là bản chốt khi trình duyệt không hỗ trợ. Lưu ý: trên Chrome, Web Speech API gửi âm thanh tới máy chủ nhận dạng của Google → phải khai báo trong README và cho tắt.
7. **"Quay lại yêu cầu trước"**: lưu lịch sử intent trong phiên (bộ nhớ, không localStorage), một chạm để hoàn tác lượt delta vừa rồi.
8. **Một tay, chữ lớn, phản hồi xúc giác**: vùng chạm ≥44px (đã có), rung nhẹ `navigator.vibrate` khi bắt đầu/dừng nghe trên Android, tương phản đủ đọc ngoài trời.

### C. Tăng điểm sáng tạo và tác động
9. **Hành động thay người dùng — "Chuẩn bị đơn"** (khớp đúng định nghĩa trợ lý trong đề): sau re-check, gom thành phiếu đơn (món, màu, size, tổng tiền đến tay, ưu đãi MoMo, hạn giao, đổi trả) + nút **"Thanh toán bằng MoMo (mô phỏng)"** hiện màn xác nhận ghi rõ *mô phỏng, không trừ tiền*. Không thu thông tin thanh toán nào. Chạm thêm chủ đề "Trợ lý thanh toán".
10. **Cảnh báo shop/giá bất thường** (chạm chủ đề **Chống lừa đảo**): `core/` thêm check `trust` dựa trên luật có số liệu — giá thấp hơn 50% trung vị cùng danh mục, shop dưới 20 đánh giá, link không khớp domain shop khai báo → nhãn vàng "Cần cẩn trọng" kèm lý do cụ thể. Luật thuần, có unit test, không để LLM phán xét. Catalog thêm 1–2 shop hư cấu "đáng ngờ" để có ca demo.
11. **Báo khi có size/về giá** (lưu theo `anon_id`, kiểm tra khi người dùng quay lại; không cần push notification): cho câu chuyện "trợ lý làm việc thay bạn cả khi bạn không mở app".

Mỗi mục là việc riêng, một commit; A làm trước khi deploy đóng băng, C chỉ làm khi A + deploy xong. Phân việc ở `docs/tasks/agy-frontend.md` mục 8 và `docs/tasks/codex-backend.md` mục 16.

## Mở rộng sang mảng khác (cho slide "Tiềm năng tác động" — không làm trong bản nộp)
Thứ dùng lại được không phải giọng nói mà là chuỗi **AI hiểu yêu cầu → code kiểm chứng dữ kiện → kiểm tra lại ngay trước khi hành động**. Mảng mới = thêm adapter nguồn dữ liệu + vài luật kiểm tra trong `core/`; lớp AI, xếp hạng, re-check, giao diện giữ nguyên.

| Mảng | Câu người dùng nói | Code kiểm chứng gì | Chủ đề đề thi |
|---|---|---|---|
| Vé phim, máy bay, tàu xe (có sẵn trong app MoMo) | "2 vé tối thứ Sáu, ngồi cạnh nhau, dưới 300 nghìn" | Ghế còn, tổng tiền gồm phí dịch vụ, giờ chiếu kịp | Trợ lý mua sắm/thanh toán |
| Hoá đơn, nạp tiền | "Trả tiền điện nước tháng này" | Số tiền so với các kỳ trước, cảnh báo tăng bất thường, nhắc trước hạn | Trợ lý thanh toán/tài chính |
| Chuyển tiền bằng giọng nói | "Chuyển cho mẹ 500 nghìn" | Người nhận khớp danh bạ đã lưu, cảnh báo người nhận mới hoặc số lớn bất thường; luôn có bước xác nhận do người dùng bấm | Trợ lý thanh toán + Chống lừa đảo |
| Kiểm tra trước khi trả tiền | Dán link shop/tin nhắn | Giá thấp bất thường, shop ít đánh giá, link không khớp domain (check `trust` đã thiết kế) | Chống lừa đảo |
| Khoản vay, ví trả sau | "Vay 10 triệu trả trong 6 tháng" | Tổng chi phí thật (lãi + phí) so với quảng cáo "0%" — nhạy cảm pháp lý, chỉ ở lộ trình | Trợ lý tài chính + Chống lừa đảo |
| Đồ ăn, đi chợ | "Bữa tối 4 người dưới 300 nghìn, giao trước 7 giờ, không hải sản" | Dị ứng là kiểm tra cứng, tổng tiền, giờ giao | Trợ lý mua sắm |
| Khách sạn, du lịch | "Đà Lạt 2 đêm, dưới 1 triệu/đêm, huỷ miễn phí" | Chính sách huỷ, tổng tiền gồm thuế phí | Trợ lý mua sắm |
| Trợ lý cho người bán | Shop chụp bảng size | Sinh `SizeChart` chuẩn (PaddleOCR), soát mô tả khớp dữ liệu → giảm đổi trả | Trợ lý bán hàng |
| Người lớn tuổi, khiếm thị | Toàn bộ luồng bằng giọng nói | Như trên, kèm đọc to kết quả | Tác động xã hội |

Gợi ý trang slide: một sơ đồ "lõi kiểm chứng ở giữa, các adapter xung quanh" + 3 mảng gần MoMo nhất (vé, chuyển tiền an toàn, kiểm tra trước khi trả tiền).

## Dữ liệu
Không sàn nào công khai API cho bên thứ ba lấy tồn kho theo biến thể, bảng size, ngày giao. Bản demo dùng **catalog hư cấu** (`data/catalog/`) qua lớp adapter; code kiểm chứng chạy thật trên dữ liệu đó. Lộ trình: adapter cho nguồn đối tác chính thức, không đổi lõi.

## Ca demo chủ đạo (hôm nay ghim `SALEAI_TODAY=2026-12-04`, thứ Sáu)
Hồ sơ: ngực 92, eo 78, vai 44, cao 172, nặng 65, form regular, TP.HCM, ngân sách mặc định 500.000đ.

1. Nói: *"Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai."* → intent: `ao_so_mi`, `phong_van`, `budget_max_vnd=500000`, hạn cuối 06/12. Màu chưa nói → AI gợi ý `trang` cho áo phỏng vấn và đánh dấu trong `inferred_fields` (chip "Trắng (gợi ý)").
2. Kết quả màu trắng: 3 mẫu đạt. "Xem mẫu bị loại":
   - **Mẫu A** — Sơ mi trắng Basic, Áo Đẹp Sài Gòn (HƯ CẤU): 459.000 + ship 55.000 = **514.000đ** → `budget` fail.
   - **Mẫu B** — Sơ mi trắng Slim, Xưởng Áo Mộc (HƯ CẤU): 449.000 + 30.000 = 479.000đ; bảng size áo L ngực 98, XL 104; cần ≥100 → XL; XL trắng hết → `stock` fail.
3. Nói: *"Đổi sang xanh nhạt, giữ mọi thứ khác."* → chỉ `color` đổi. Còn **2** mẫu:
   - Sơ mi Oxford xanh nhạt, Nhà May Gió (HƯ CẤU): 399.000 + 30.000 − voucher MoMo 20.000 = **409.000đ**, size L (ngực áo 102), giao 05–06/12 → đạt hết.
   - Sơ mi Linen xanh nhạt, Tiệm Vải Lam (HƯ CẤU): 369.000 + 28.000 = 397.000đ, giao 06–08/12 → `Có thể giao trễ`.
4. Chọn mẫu Oxford → re-check: giá vẫn 399.000 (tổng 409.000đ), size L còn 3 → `Mở trên sàn`. Màn đổi giá (`DEMO_MODE`): 419.000 → tổng 429.000đ, vẫn trong ngân sách.

## Chỉ số
1. Thời gian tới món đầu tiên đạt 100% điều kiện.
2. Tỷ lệ gợi ý vi phạm (sai size, vượt tổng tiền sau ship, trễ hạn) — mục tiêu 0 nhờ lọc cứng.
3. Độ chính xác intent/delta trên `eval/intent/cases.jsonl`.
