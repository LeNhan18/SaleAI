---
description: Kiểm tra toàn bộ trước khi commit hoặc nộp bài — test, lint, kiểu, build, quét quy tắc miền. Trả về READY hoặc NOT-READY.
---
Chạy lần lượt, ghi kết quả từng bước (thiếu toolchain thì ghi "bỏ qua: chưa cài X"):

1. Backend test: `cd backend && python -m pytest -q`
2. Backend lint: `cd backend && ruff check .`
3. Frontend kiểu: `cd frontend && npx tsc --noEmit`
4. Frontend build: `cd frontend && npm run build` (khi đổi cấu hình/phụ thuộc, hoặc trước khi nộp)
5. Quét quy tắc miền bằng Grep:
   - Hàm công khai mới trong `backend/saleai/core/` không có test trong `backend/tests/core/`?
   - `print(` trong `backend/saleai/`, `console.log` trong `frontend/app|components|lib`?
   - `dangerouslySetInnerHTML`, hoặc `localStorage` lưu thứ khác ngoài `anon_id`?
   - Shop trong `data/catalog/` thiếu "(HƯ CẤU)" hoặc link không phải `example.com/saleai-demo`?
   - Frontend tự cộng tiền (`price_vnd +`, `shipping_fee_vnd +`)?
6. Diff chạm `backend/saleai/core/`, `services/` hoặc `schemas/`: gọi `correctness-reviewer` (truyền danh sách file).
7. Diff chạm `backend/saleai/ai/`, `prompts/`, upload âm thanh, SQLite: gọi `security-reviewer`.
8. Diff chạm `data/catalog/` hoặc lưu trữ hồ sơ: gọi `data-guard`.

**READY** chỉ khi 1–3 sạch, bước 5 không vi phạm, mọi reviewer được gọi trả PASS. Ngược lại **NOT-READY** kèm danh sách việc theo thứ tự ưu tiên.
