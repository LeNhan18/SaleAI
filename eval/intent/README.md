# Eval intent / delta

`cases.jsonl`: mỗi dòng `{"id", "text", "current": ShoppingIntent|null, "expect": {trường: giá trị}, "expect_changed": [..]}`.
`run_intent_eval.py` (Codex viết) gọi `/shop/intent` ở `AI_MODE=live`, chấm đúng/sai từng trường kỳ vọng, ghi `eval/results/intent-<ngày>.json` (không commit). Báo: tỉ lệ đúng từng trường, tỉ lệ delta chỉ đổi đúng trường, p50/p90 thời gian.
