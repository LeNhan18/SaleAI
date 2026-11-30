# Chạy backend demo

Worktree backend: `E:\SaleAI-backend-codex`, nhánh `feat/backend-codex`.
Workspace `E:\SaleAI` dành cho frontend đang làm đồng thời; không đổi nhánh ở đó.

```powershell
cd E:\SaleAI-backend-codex\backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.\.venv\Scripts\Activate.ps1
$env:AI_MODE="mock"
$env:SALEAI_TODAY="2026-12-04"
$env:DEMO_MODE="1"
python -m uvicorn saleai.main:app --host 127.0.0.1 --port 8000
```

Chỉ tạo venv khi chưa có. Không đọc/tạo `.env`. SQLite tự tạo khi khởi động ở
`backend/.data/saleai.sqlite3`; `DB_PATH` có thể chỉ đến tệp riêng khi thử nghiệm.
`PUT /shop/profile` lưu hồ sơ; `temp_profile` chỉ ở request. DELETE xóa hồ sơ và
snapshot recheck trong RAM. Snapshot có TTL 5 phút, giới hạn 512 bản ghi; khi
không có snapshot trước đó, recheck vẫn kiểm dữ kiện hiện tại nhưng không có
baseline để liệt kê thay đổi. Không có `anon_id` thì không ghi snapshot dùng chung.

## Xác minh

```powershell
python -m pytest -q
ruff check .
ruff check ../eval
```

Test so sánh fixture frontend bao gồm offer, tiền, size, ETA, stock, score,
checks, reasons, thứ tự và gợi ý nới điều kiện; chỉ bỏ qua wording của
message/summary và timestamp kiểm tra thực tế. Test toàn luồng gọi intent →
search trắng → delta → search xanh → recheck, sau khi lưu hồ sơ demo.

Đã kiểm HTTP qua Uvicorn ở mock và ngày ghim: trắng 3 mẫu; xanh 2 mẫu
429.000đ/397.000đ; tăng giá Oxford cho tổng 449.000đ và score 0,86.
Frontend chỉ hiển thị các giá trị API này; kiểm tsc/build bằng biến tiến trình
`NEXT_PUBLIC_USE_MOCKS=1` như quy định AGENTS.md. Chưa kiểm thao tác UI trên điện thoại.

Score hiệu chỉnh được người dùng chấp thuận: xem [SCORING.md](SCORING.md).
Eval 36 ca và cách chạy xem [eval/intent/README.md](../eval/intent/README.md).
Live intent/STT/summary được test bằng stub, chưa kiểm model thực. Chạy `/eval`
khi server live sẵn sàng theo quy trình của dự án; không dùng kết quả mock để
công bố độ chính xác model.

## Constrained decoding (mục 10)

Chỉ đường live dùng `LLM_STRUCTURED_MODE=guided_json` cho vLLM cũ hoặc
`LLM_STRUCTURED_MODE=structured_outputs` cho vLLM mới; mặc định `off` giữ đường
JSON schema đã có. `LLM_GUIDED_JSON=1` là bí danh bật guided_json khi chưa chọn mode.
Với urllib, trường của `extra_body` được ghép ở top-level payload HTTP.
Server trả 400/422 kèm lỗi tham số không hỗ trợ thì thử lại đúng một lần bằng
payload cũ, log một dòng cố định, không log phản hồi hay nội dung người dùng.
Validate Pydantic và retry của intent vẫn giữ nguyên.

Tham chiếu: https://docs.vllm.ai/en/stable/features/structured_outputs/

## So khớp phong cách (mục 12)

Tùy chọn `.[semantic]` thêm sentence-transformers để encode CPU. Mặc định tắt;
chỉ live với `SEMANTIC_MATCHING=1` mới dùng. Cần model
`sentence-transformers/all-MiniLM-L6-v2` đã có trong cache local. Không tự tải khi
đang xử lý request. Nếu thiếu thư viện/model hoặc encode lỗi thì bỏ qua im lặng;
lỗi được ghi nhớ đến khi khởi động lại để không nạp lặp gây chậm demo.

Model lazy-load ở `ai/`, orchestration ở `services/`; core/match chỉ tính cosine
thuần từ vector được truyền vào, ngưỡng cố định 0,6. Chỉ thêm lý do phong cách
khi chưa khớp chuỗi title/material; không đổi score, thứ tự, checks hoặc all_pass.
Test dùng encoder giả, không tải model thật; chất lượng tiếng Việt chưa đo.
API tham chiếu: https://sbert.net/docs/package_reference/sentence_transformer/model.html
