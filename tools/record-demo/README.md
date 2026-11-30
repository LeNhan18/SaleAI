# Quay video demo tự động

Playwright mở SaleAI ở khung điện thoại 390×844, đi hết ca demo chủ đạo trong `docs/product.md` (nói → AI hiểu → kiểm chứng → đổi sang xanh nhạt → kiểm tra lại giá → hồ sơ), chèn phụ đề và hiệu ứng chạm, rồi xuất MP4 H.264 vào `demo-video/` (đã gitignore).

Cần: Node 20+, `ffmpeg` trong PATH.

```powershell
cd tools/record-demo
npm install
npm run setup
```

## Quay bản xem trước (dữ liệu mẫu)
```powershell
cd frontend
$env:NEXT_PUBLIC_USE_MOCKS="1"; npm run build; npx next start -p 3005
```
Ở cửa sổ khác:
```powershell
cd tools/record-demo
npm run record
```

## Quay video nộp bài (bản đã deploy, AI chạy thật)
Đề thi yêu cầu video quay sản phẩm chạy thật, tối đa 3 phút. Trỏ vào link đã deploy:
```powershell
cd tools/record-demo
$env:BASE_URL="https://<link-đã-deploy>"; $env:OUT_NAME="saleai-nop-bai.mp4"; npm run record
```
Kịch bản bấm theo nhãn nút trên giao diện và số liệu của ca demo (mẫu bị loại 514.000đ, giá đổi 419.000đ). Khi chạy với backend thật:
- Ghim `SALEAI_TODAY=2026-12-04` và bật `DEMO_MODE=1` trên một bản backend riêng để số khớp ca demo và có bước đổi giá; không bật trên bản công khai cho giám khảo.
- Bước đổi giá dùng `?drift=1` của chế độ mock; với backend thật, gọi `POST /shop/demo/drift` trước bước này thay cho dòng `history.replaceState` trong `record.js`.
- Nếu nhãn nút hoặc phụ đề không còn khớp giao diện, sửa trong `record.js`.

Mic dùng thiết bị giả của Chromium (chỉ là âm báo), nên với backend thật faster-whisper sẽ không ra đúng câu. Nếu không có nút "Dùng câu này" sau 10 giây, kịch bản tự chuyển sang chip gợi ý. Muốn bỏ hẳn bước nói: đặt `$env:SKIP_VOICE="1"`. Muốn video nộp bài có giọng nói thật, quay tay đoạn nói rồi ghép.
