# Đề bài Antigravity (agy) — frontend SaleAI (vòng 1, hạn 01/12 tối)

Nhánh: `feat/frontend-agy` · Vùng: `frontend/**` · Đọc trước: `AGENTS.md`, `CLAUDE.md`, `docs/product.md`, `docs/api-contract.md`.

Khung đã có: Next.js 15 + Tailwind (màu hồng MoMo trong `tailwind.config.ts`, tên `teal-*`), `lib/api.ts` (đủ kiểu + hàm `transcribe, parseIntent, search, recheck, getProfile, saveProfile, deleteProfile`), `mocks/*.json` (ca demo chủ đạo), `components/LoadingState, ErrorState, BigButton, AppHeader`. Dựng UI với `NEXT_PUBLIC_USE_MOCKS=1`; khi backend xong chỉ đổi biến môi trường.

Mỗi mục một commit; `npx tsc --noEmit && npm run build` sạch trước khi sang mục sau. Mobile-first (thử khung 390×844), vùng chạm ≥ 44px.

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

## Xong khi
Chạy hết 4 bước ca demo trong `docs/product.md` bằng mock trên điện thoại; `tsc` + `build` sạch; không `any`, không `console.log`. Câu hỏi → `docs/tasks/agy-questions.md`.
