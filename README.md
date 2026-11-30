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

## Chủ đề dự thi
**Trợ lý AI → Trợ lý mua sắm** (đề thi MoMo Tech Contest 2026: "đại diện người dùng trong hành trình mua sắm trực tuyến"). Người dùng mục tiêu: người mua sắm trực tuyến cá nhân, đặc biệt người mua quần áo hay gặp sai size, phí ship ẩn, giao trễ. AI là lõi: hiểu yêu cầu bằng giọng nói/chữ nhiều lượt (kể cả đổi ý giữa chừng) thành điều kiện có cấu trúc; phần kiểm chứng số liệu do code thuần đảm nhận để AI không bịa giá, size, ngày.

## Khai báo dữ liệu (Điều 11–12 Thể lệ)
| Dữ liệu | Nguồn | Phạm vi sử dụng | Căn cứ được phép dùng |
|---|---|---|---|
| Catalog sản phẩm, shop, bảng size, tồn kho, phí ship (`data/catalog/`) | **Đội tự tạo, hoàn toàn hư cấu.** Mọi shop có hậu tố "(HƯ CẤU)", link trỏ `example.com/saleai-demo` | Chỉ để demo và chấm thi | Dữ liệu tự tạo, không sao chép hay cào từ sàn thương mại điện tử nào |
| Số đo cơ thể, khu vực, ngân sách (hồ sơ) | Người dùng tự nhập, có thể bỏ trống | Chỉ để chọn size/tính hạn giao cho chính người đó | Người dùng chủ động nhập; khoá bằng `anon_id` ngẫu nhiên, không đăng ký, không thu thập tên/SĐT/email; xoá được bất cứ lúc nào (`DELETE /shop/profile`) |
| Giọng nói | Người dùng ghi âm khi bấm mic | Chuyển thành chữ rồi bỏ | Xử lý trong bộ nhớ, không ghi file, không log transcript |

Không dùng dữ liệu cá nhân hay dữ liệu doanh nghiệp thật nào.

## Công nghệ sử dụng
- Backend: Python 3.12, FastAPI, Pydantic v2, SQLModel/SQLite.
- AI: Qwen2.5-7B-Instruct (Apache-2.0) phục vụ qua vLLM với JSON schema; faster-whisper (MIT) chuyển giọng nói thành chữ; PaddleOCR-VL (Apache-2.0, tùy chọn) đọc ảnh bảng size.
- Frontend: Next.js 15, React 19, TypeScript, Tailwind CSS 3 (PWA, ưu tiên điện thoại), Web Audio API cho voice orb.

## Thư viện mã nguồn mở
FastAPI (MIT), Pydantic (MIT), SQLModel (MIT), Uvicorn (BSD-3), python-multipart (Apache-2.0), vLLM (Apache-2.0), faster-whisper (MIT), PaddleOCR (Apache-2.0), Next.js (MIT), React (MIT), Tailwind CSS (MIT), TypeScript (Apache-2.0), pytest (MIT), Ruff (MIT).

## Tài sản có sẵn (Điều 12.5, 28.1 Thể lệ)
- **[CẦN ĐỘI XÁC NHẬN]** Khung giao diện ban đầu (Next.js + Tailwind, các component `LoadingState`, `ErrorState`, `BigButton`, `AppHeader`) có dấu vết tái sử dụng từ dự án trước tên "AnTâm". Nếu đúng, ghi rõ tên dự án, chủ sở hữu và phần đã tái sử dụng ở đây; nếu không, xoá dòng này.
- Bộ harness phát triển trong `.claude/` (hook, agent, lệnh `/verify`, `/eval`) — công cụ hỗ trợ quy trình, không phải tính năng sản phẩm.

Mọi phần còn lại được đội làm trong thời gian cuộc thi (từ 20/11/2026).

## Công cụ AI đã dùng trong quá trình phát triển (Điều 28.4 Thể lệ)
Đội dùng các công cụ AI hỗ trợ lập trình, do chính các thành viên đội điều khiển và chịu trách nhiệm duyệt từng thay đổi:
- **Claude Code** (Anthropic): lập kế hoạch, viết tài liệu kiến trúc, review, một phần mã frontend.
- **Codex** (OpenAI): phần lớn mã backend, catalog hư cấu, bộ eval.
- **Antigravity** (Google): phần lớn mã frontend.

Phân vùng và quy tắc cho từng công cụ ở [`AGENTS.md`](AGENTS.md). Không có người ngoài đội tham gia xây dựng sản phẩm.
