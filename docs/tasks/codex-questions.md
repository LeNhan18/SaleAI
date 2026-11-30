# Câu hỏi của Codex

Ghi: ngày · câu hỏi · phần bị chặn · đề xuất. Lê trả lời ngay dưới.

- 30/11/2026 · Score mock mâu thuẫn công thức v1.0 (chỉ đổi giá Oxford làm 0,88 → 0,86). Người dùng đã cho phép ưu tiên score mock và bổ sung quy tắc score. Tài liệu hiệu chỉnh ở backend, không sửa hợp đồng chung.

- 30/11/2026 · Đã đọc bản task 9–13, ROADMAP, ARCHITECTURE và hợp đồng cập nhật trong workspace E:/SaleAI (tài liệu chưa commit sang nhánh backend). Không tự merge hoặc sửa file người dùng.
- Mục 9: người dùng duyệt sửa reasons Linen thành Rẻ hơn 12.000đ (409.000 − 397.000), thay 32.000đ cũ trong fixture frontend. Đề nghị agy cập nhật fixture. Score vẫn theo tổng trước MoMo để giữ score 0,88/0,86 như mock. Schema từ chối voucher âm/vượt giá+ship khi biết ship; core vẫn chặn total >= 0.
- Mục 13: người dùng đã duyệt hợp đồng POST /shop/ocr/size-chart, multipart image PNG/JPEG <=5MB và measure_type=garment|body bắt buộc, trả SizeChart; không lưu ảnh, lỗi an toàn nếu thiếu dữ kiện/OCR không sẵn sàng. Đề nghị chủ tài liệu bổ sung vào api-contract.md.
- Mục 10: tài liệu vLLM hiện tại đã thay guided_json bằng structured_outputs.json từ v0.12.0; giữ chế độ guided_json tương thích yêu cầu và thêm chế độ structured_outputs, fallback bounded không log dữ liệu. https://docs.vllm.ai/en/stable/features/structured_outputs/
