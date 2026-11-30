---
description: Đo độ chính xác intent/delta trên eval/intent/cases.jsonl bằng LLM thật (vLLM). Hỏi xác nhận trước khi chạy.
---
1. Hỏi người dùng xác nhận server vLLM đang chạy và đã đặt `LLM_BASE_URL` trong tiến trình (không đọc `.env`).
2. Chạy `cd backend && python ../eval/run_intent_eval.py`.
3. Báo: tỉ lệ đúng từng trường, tỉ lệ delta chỉ đổi đúng trường, số ca `needs_clarification` sai, p50/p90 thời gian; so với lần trước trong `eval/results/` nếu có. Không dán transcript dài.
