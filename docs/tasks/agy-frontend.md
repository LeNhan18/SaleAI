# Đề bài Antigravity (agy) — frontend SaleAI (vòng 1, hạn 01/12 tối)

Nhánh: `feat/frontend-agy` · Vùng: `frontend/**` · Đọc trước: `AGENTS.md`, `CLAUDE.md`, `docs/product.md`, `docs/api-contract.md`.

Khung đã có: Next.js 15 + Tailwind (màu hồng MoMo trong `tailwind.config.ts`, tên `teal-*`), `lib/api.ts` (đủ kiểu + hàm `transcribe, parseIntent, search, recheck, getProfile, saveProfile, deleteProfile`), `mocks/*.json` (ca demo chủ đạo), `components/LoadingState, ErrorState, BigButton, AppHeader`. Dựng UI với `NEXT_PUBLIC_USE_MOCKS=1`; khi backend xong chỉ đổi biến môi trường.

Mỗi mục một commit; `npx tsc --noEmit && npm run build` sạch trước khi sang mục sau. Mobile-first (thử khung 390×844), vùng chạm ≥ 44px.

## 0. Phong cách UI — hiện đại, kiểu "voice mode" của ChatGPT
Áp dụng cho màn hình chính (mục 1), không đổi logic/dữ liệu đã có — chỉ thay cách trình bày trạng thái giọng nói.
- **Voice orb** thay cho nút mic phẳng: một hình cầu/blob gradient (dùng bảng màu hồng MoMo `teal-*` đã cấu hình trong `tailwind.config.ts`, không thêm màu ngoài token), chiếm phần lớn màn hình khi ở trạng thái nghe — giống trải nghiệm "voice mode" của ChatGPT: tối giản, full-screen, ít chữ, chuyển động là trọng tâm.
- 4 trạng thái của orb, chuyển bằng CSS animation/transition (không cần thêm thư viện animation nếu CSS thuần đủ đẹp; nếu cần mượt hơn và đã có sẵn trong `package.json` thì dùng, không thêm dependency mới chỉ cho việc này):
  - `idle`: orb "thở" nhẹ (scale nhịp chậm).
  - `listening`: orb pulse theo biên độ âm thanh thật — dùng Web Audio API `AnalyserNode` trên chính luồng `MediaRecorder` ở client (không gửi gì thêm lên server, không đổi hợp đồng API) để lấy mức âm lượng, map sang scale/glow của orb.
  - `processing` (đang gọi `transcribe`/`parseIntent`): orb chuyển động quay/loading nhẹ.
  - `done`: orb mờ dần, thu nhỏ lại, nhường chỗ cho transcript + chip điều kiện (mục 1–2 giữ nguyên hành vi).
- Vẫn giữ nguyên: giữ/chạm để ghi âm, ô gõ chữ thay thế luôn có sẵn (có nút rõ ràng để chuyển từ voice orb sang gõ chữ, không bắt buộc dùng giọng nói), transcript hiện ra chạm để sửa được, `needs_clarification` hỏi lại một câu ngắn.
- Không phá quy tắc cứng: không `localStorage` gì ngoài `anon_id`, không `console.log`, không tự tính tiền/size/ngày, vùng chạm ≥44px, component client có `"use client"`, không `any`.
- Làm **sau khi** mục 1–7 bên dưới đã chạy đúng chức năng và test sạch — đây là lớp "skin" lại trải nghiệm nhập liệu giọng nói, không phải thay logic. Nếu hết thời gian, giữ nguyên nút mic hiện tại (không chặn "Xong khi" của đề bài).

## 0.1 (Tùy chọn, rủi ro cao nhất toàn đề bài) Ghi theo đoạn gần thời gian thực + speculative intent
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.2. Chỉ làm sau mục 0 và 1–7 đã xong, sau khi backend có `WS /shop/transcribe/stream` (mục 15 của Codex) chạy được — nếu backend chưa có, bỏ qua an toàn, giữ `POST /shop/transcribe` như cũ.
- `MediaRecorder` dùng `timeslice` ~800–1200ms, gửi từng chunk qua `WebSocket` tới `/shop/transcribe/stream` ngay khi có (không chờ dừng ghi).
- Nhận `{"type":"partial",...}` → hiện tạm trong voice orb (không coi là transcript cuối, không gọi `/shop/intent`); nhận `{"type":"final",...}` → đây mới là transcript hiển thị để sửa (như mục 1).
- **Speculative**: ngay khi nhận `final`, gọi ngầm `parseIntent(text, current)` (hàm có sẵn trong `lib/api.ts`, không đổi) bằng `AbortController` lưu lại; vẫn hiện transcript cho người dùng sửa như bình thường. Người dùng sửa chữ → abort fetch cũ. Người dùng bấm "Dùng câu này" mà không sửa gì → dùng ngay kết quả đã fetch sẵn (không gọi lại), coi như độ trễ ~0. Có sửa → gọi `parseIntent` lại với câu đã sửa như luồng hiện tại.
- Trình duyệt không hỗ trợ WebSocket hoặc kết nối lỗi → tự rơi về `MediaRecorder` + `transcribe` (mục 1) như cũ, không báo lỗi gây gián đoạn.
- Không đổi quy tắc cứng: không log gì ra console, không lưu audio/transcript vào localStorage.

## 1. Màn hình chính `/` — ô yêu cầu
- Nút mic lớn (giữ hoặc chạm để ghi, `MediaRecorder` → `transcribe`), có trạng thái đang nghe/đang xử lý; ô gõ chữ thay thế (luôn có).
- **Transcript** hiện ngay dưới mic, chạm để sửa, nút "Dùng câu này" → `parseIntent(text, current)`.
- `needs_clarification` → hỏi lại một câu ngắn, không đoán.

## 2. Chip điều kiện
- Một chip cho mỗi điều kiện: danh mục, màu, ngân sách "≤ 500.000đ cả ship", hạn "Nhận trước T2 (06/12)", "Số đo: hồ sơ của tôi" / "Hồ sơ tạm".
- Trường trong `inferred_fields` có hậu tố "(gợi ý)".
- Sau lượt `mode=delta`: chip thuộc `changed_fields` nháy sáng (class `chip-flash` có sẵn trong `globals.css`), chip khác giữ nguyên.
- Chạm chip → sửa nhanh hoặc bỏ điều kiện, rồi gọi lại `search`.

## 3. Kết quả
- Dòng đầu: "Có N mẫu đạt đủ điều kiện" (N ≤ 5, có 2 thì nói 2).
- Thẻ `RankedOffer`: tên, shop, màu, **tổng tiền** `formatVnd(total_vnd)` + dòng nhỏ "giá X + ship Y", size gợi ý, ngày giao, `summary`, `reasons` dạng tag.
- Nhãn trạng thái từ `checks`: `unverified` → nhãn vàng theo `reason` (`may_be_late` "Có thể giao trễ", `no_size_chart` "Chưa xác nhận độ vừa", `stock_unknown`/`eta_unknown` "Chưa xác minh").
- "Vì sao?" mở danh sách `checks` (✓ / ✗ / ? + `message`).
- `relax_suggestions` → nút "Nới lên 550.000đ (+1 mẫu)" → cập nhật intent, gọi lại search.

## 4. Mẫu bị loại
- Nút "Xem N mẫu bị loại" dưới kết quả → danh sách `rejected`, mỗi mẫu hiện **check fail** nổi bật bằng `message` (vd "459.000đ + ship 55.000đ = 514.000đ, vượt 500.000đ", "Hết size XL màu trắng").

## 5. Re-check + Mở trên sàn
- Chạm thẻ → bottom sheet: spinner "Đang kiểm tra lại giá & tồn kho…" → `recheck`.
- `unchanged`: "✓ Giá vẫn …, còn size L, kiểm tra lúc 20:47" + nút **Mở trên sàn** (`open_url`, tab mới, `rel="noopener noreferrer"`).
- `changed`: liệt kê `changes` (trước → sau), vẫn cho mở. `no_longer_fits`: báo rõ, gợi ý quay lại danh sách. `unavailable`: nhãn "Chưa xác minh lại", vẫn cho mở kèm cảnh báo.
- Mock đổi giá: thêm `?drift=1` vào URL.

## 6. Hồ sơ `/profile`
- Form số đo (ngực, eo, vai, cao, nặng), form áo, khu vực, ngân sách mặc định → `saveProfile`. Hướng dẫn đo ngắn bằng chữ.
- Nút "Xoá toàn bộ dữ liệu" (hỏi xác nhận) → `deleteProfile` + `resetAnonId`.
- Trên màn chính, khi `intent.profile_mode = "temp"`: hiện form số đo tạm gọn (không lưu), dùng làm `temp_profile`.

## 7. Hoàn thiện
- Loading/Error dùng component có sẵn; không màn trắng khi lỗi mạng.
- Bỏ mọi chữ còn sót của AnTâm; metadata/manifest đã đổi sang SaleAI.

## 8. Trải nghiệm cho giám khảo dùng thử (theo đề thi — xem `docs/product.md` mục "Trải nghiệm ưu tiên")
Làm theo thứ tự, mỗi việc một commit. **8.1–8.4 phải xong trước khi deploy đóng băng** (hạn 03/12).
- 8.1 Màn mở đầu: 1 dòng giới thiệu + 3 chip câu mẫu bấm là gọi `parseIntent`; voice orb và ô gõ chữ cùng hiện.
- 8.2 Chưa có hồ sơ → form gọn 2 trường (ngực, form) ngay dưới kết quả, nút "Bỏ qua" và "Lưu cho lần sau" (chỉ gọi `saveProfile` khi bấm lưu); điền xong thì gọi lại `search`.
- 8.3 `needs_clarification` chứa `category` hoặc danh mục ngoài catalog → câu rõ ràng "Bản demo hiện có áo sơ mi, áo thun, quần, váy…" + chip câu mẫu.
- 8.4 Trạng thái chờ có chữ theo từng bước (nghe → hiểu → kiểm tra).
- 8.5 Đọc to `summary` bằng `window.speechSynthesis` (`lang="vi-VN"`), nút bật/tắt; trình duyệt không có giọng tiếng Việt thì ẩn nút.
- 8.6 (Tùy chọn) Web Speech API hiển thị chữ tức thì khi đang nói, rơi về `transcribe` khi không hỗ trợ; có nút tắt; báo cho người dùng biết trình duyệt có thể gửi âm thanh tới dịch vụ nhận dạng của nhà cung cấp trình duyệt.
- 8.7 "Quay lại yêu cầu trước": ngăn xếp intent trong state của phiên (không localStorage).
- 8.8 (Sau khi Codex xong mục 16.1) Phiếu "Chuẩn bị đơn" sau re-check + nút "Thanh toán bằng MoMo (mô phỏng)" → màn xác nhận ghi rõ *mô phỏng, không trừ tiền*; không có ô nhập thẻ/tài khoản.
- 8.9 (Sau khi Codex xong mục 16.2) Hiện nhãn vàng "Cần cẩn trọng" cho check `trust` = `unverified`, nội dung lấy từ `message`.

## Xong khi
Chạy hết 4 bước ca demo trong `docs/product.md` bằng mock trên điện thoại; `tsc` + `build` sạch; không `any`, không `console.log`. Câu hỏi → `docs/tasks/agy-questions.md`.
