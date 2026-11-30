# SaleAI — Mua đúng ngay lần đầu

Trợ lý mua sắm bằng giọng nói cho MoMo Tech Contest 2026. **AI hiểu bạn muốn gì; hệ thống kiểm chứng điều đó có thật**: size theo bảng size riêng của từng shop, tổng tiền đến tay sau ship, kịp hạn giao, còn đúng biến thể màu × size — rồi mới gợi ý, và kiểm tra lại lần nữa trước khi bạn mở trang chốt đơn.

- Ý tưởng, tính năng, ca demo: [`docs/product.md`](docs/product.md)
- Hợp đồng API: [`docs/api-contract.md`](docs/api-contract.md)
- Kiến trúc hệ thống chi tiết: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- Kế hoạch thực hiện tới hạn nộp: [`docs/ROADMAP.md`](docs/ROADMAP.md)
- Quy ước cho người và agent: [`AGENTS.md`](AGENTS.md), [`CLAUDE.md`](CLAUDE.md)

## Kiến trúc
```
Mic → faster-whisper → transcript (sửa được)
Chữ → Qwen2.5-7B (vLLM, JSON schema) → ShoppingIntent | IntentDelta → backend áp delta, tính hạn giao
Intent + hồ sơ → Adapter (catalog hư cấu) → Offer[] → core kiểm chứng: Đạt / Không đạt / Chưa xác minh
     → lọc cứng → xếp hạng → top ≤ 5 + mẫu bị loại + gợi ý nới điều kiện → câu tóm tắt (LLM + judge)
Chọn món → re-check giá & tồn kho → Mở trên sàn
```

## Chạy local
```powershell
# Backend (mock, không cần GPU)
cd backend
uv venv --python 3.12 .venv; .\.venv\Scripts\activate
uv pip install -e ".[dev]"
$env:SALEAI_TODAY="2026-12-04"; $env:DEMO_MODE="1"
uvicorn saleai.main:app --reload

# Backend với AI thật (GPU + server vLLM)
uv pip install -e ".[dev,voice]"
python -m saleai.run_live --base-url http://<server>:8000/v1 --model qwen2.5-7b --host 0.0.0.0

# Frontend
cd frontend
npm install
$env:NEXT_PUBLIC_USE_MOCKS="1"   # chỉ giao diện, không cần backend
npm run dev
```

## Dữ liệu
Bản demo dùng catalog **hư cấu** (`data/catalog/`) qua lớp adapter; không cào dữ liệu sàn thật. Kết nối nguồn đối tác chính thức là việc của lộ trình, không đổi phần lõi kiểm chứng.

## Mã nguồn mở sử dụng
FastAPI, Pydantic, SQLModel/SQLite, vLLM, Qwen2.5-7B-Instruct, faster-whisper, PaddleOCR-VL (P1), Next.js, React, Tailwind CSS.
