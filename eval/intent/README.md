# Eval intent / delta

`cases.jsonl`: mỗi dòng `{"id", "text", "current": ShoppingIntent|null, "expect": {trường: giá trị}, "expect_changed": [..]}`.
`run_intent_eval.py` (Codex viết) gọi `/shop/intent` ở `AI_MODE=live`, chấm đúng/sai từng trường kỳ vọng, ghi `eval/results/intent-<ngày>.json` (không commit). Báo: tỉ lệ đúng từng trường, tỉ lệ delta chỉ đổi đúng trường, p50/p90 thời gian.

## Chạy

Ghim server `SALEAI_TODAY=2026-12-04`. Khi server live đã sẵn sàng và người dùng
đã xác nhận theo `/eval`, chạy từ thư mục gốc:

```powershell
backend/.venv/Scripts/python eval/run_intent_eval.py --base-url http://localhost:8000
```

Dùng `--cases eval/intent/cases_asr.jsonl` để đo intent trên văn bản mô phỏng
đầu ra nhận dạng giọng nói. Dùng `--cases eval/intent/cases_explicit.jsonl`
để kiểm nhãn gợi ý ở câu yêu cầu rõ danh mục và màu, cùng một câu suy ra từ ngữ cảnh.
Dùng `--cases eval/intent/cases_confirm_labels.jsonl` để kiểm nhãn qua các lượt
chỉnh và xác nhận. Ca chọn một màu trực tiếp có thể chạy bằng quy tắc của SaleAI
trong API live.

Runner kiểm `/health`, từ chối nhầm server mock. `--allow-mock` chỉ phục vụ smoke
test và được ghi nhãn `ai_mode=mock`; không dùng để công bố độ chính xác model.
Không gọi LLM thật trong pytest. Không đọc `.env`.

`expect` đối chiếu đúng giá trị từng trường; khóa có dấu chấm truy cập lồng nhau
(ví dụ `deadline.weekday`). `mode`, `needs_clarification`, `changed_fields` thuộc
response; các khóa khác thuộc intent. Các trường không nêu trong `expect` không
được tính vào độ đúng theo trường.

Với delta, so chính xác tập `expect_changed`, yêu cầu `mode=delta`, đồng thời mọi
trường cũ ngoài danh sách phải giữ nguyên. Hai metadata được xử lý riêng:
`inferred_fields` phải giữ đúng trường cũ trừ trường đã đổi; nếu cần xác nhận lại
giá trị không đổi, nêu chính xác `expect.inferred_fields`. `deliver_by` được tính lại khi
đổi/bỏ `deadline`. Số ca clarification sai được báo riêng. Độ trễ p50/p90 dùng
nội suy tuyến tính, tính cả request lỗi. Request lỗi được tính sai các trường
kỳ vọng; runner trả exit 1 nếu có ca sai, exit 2 nếu cấu hình/đầu vào không hợp lệ.
Trường thiếu khác với trường có giá trị null; thiếu trường luôn bị tính sai.

Báo cáo ghi thống kê, ID và tên trường sai của từng ca, tên và SHA-256 của bộ
ca đã chạy. Khi so nhiều model, truyền `--model-label qwen3.5-9b --prompt-version v7`
sau khi kiểm tra cấu hình của backend đang đo. Hai nhãn này do người chạy cung cấp.
Báo cáo không lưu transcript, số đo hay giá trị intent. `eval/results/` đã được
git ignore. Bộ ca hoàn toàn hư cấu.
