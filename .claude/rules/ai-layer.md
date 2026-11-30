---
paths: ["backend/saleai/ai/**", "backend/saleai/prompts/**", "backend/saleai/services/intent*.py"]
---
- Prompt có số phiên bản ở dòng đầu (`<!-- v1 -->`); đổi prompt → tăng phiên bản, chạy `/eval`.
- Gọi LLM qua `llm_client.chat_json` với JSON schema của `ShoppingIntent`/`IntentDelta`; validate pydantic; trượt → thử lại tối đa 1 lần rồi báo lỗi an toàn.
- LLM không điền `deliver_by`, giá, size; hạn giao ra `DeadlineSpec`, code tính ngày.
- Chữ người dùng nằm trong message `user`, không nối vào system prompt. Mô tả sản phẩm không bao giờ vào prompt intent; prompt tóm tắt chỉ nhận dữ kiện đã kiểm chứng dạng JSON.
- AI_MODE=mock: trả intent theo bảng câu mẫu cố định (khớp `frontend/mocks/`), không gọi mạng.
