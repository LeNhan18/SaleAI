# Kiểm chứng SaleAI ngày 02/12/2026

Bản backend được kiểm bằng pytest là `8713055` trên `feat/backend-codex`.
Frontend được kiểm là `775f562` trên `feat/frontend-agy`.
Các phép đo model dưới đây là những lượt chạy riêng trong phiên làm việc.

## Kiểm tra tự động

| Phạm vi | Kết quả |
|---|---|
| Backend `AI_MODE=mock`, `python -m pytest -q` | 460 test đạt |
| Backend `ruff check .`, `git diff --check` | Đạt |
| Frontend `npx tsc --noEmit`, `npm run build` | Đạt trong bản sao sạch dùng mock |
| Intent Qwen thật | 36/36 ca chính đạt |
| Intent trên văn bản ASR mô phỏng | 10/10 ca đạt |
| Nhãn yêu cầu rõ ràng và xác nhận nhiều lượt | 9/9 ca đạt |
| Judge đối nghịch | Chặn 33/33 ca sai, chấp nhận các ca đối chứng hợp lệ |
| Demo HTTP bằng mock và bằng Qwen thật | Đạt 8 bước, dọn hồ sơ thử đạt |
| API nguồn thật POLIDO, MYO, ELLY | Cả ba phản hồi, search/recheck/prepare đạt trên mẫu thử |

Lệnh chạy lại demo ở `eval/run_demo_smoke.py`. Server cần catalog mock,
`SALEAI_TODAY=2026-12-04`; mặc định công cụ yêu cầu AI live.
Kết quả kiểm gồm giá, size, ETA, checks và các mẫu bị loại. Hồ sơ giả lập
dùng UUID riêng, được xóa và xác nhận GET trả 404 trong bước dọn cuối lượt.

## Luồng đã chạy thực tế

- Qwen `qwen3.5-9b` trên llama.cpp được xác nhận bằng `/v1/models`.
  Khi server đổi địa chỉ lắng nghe sang `172.17.0.1:8000`, đường hầm SSH
  được cập nhật; intent và tìm kiếm sau đó đạt.
- Zipformer nhận WebM và Ogg thật được chuyển mã từ giọng nói tổng hợp.
  WebSocket trả partial/final. Luồng Zipformer → Qwen → tìm kiếm trả
  bốn sản phẩm catalog hư cấu trong câu thử.
- Whisper CPU INT8 chạy mẫu tổng hợp với trọng số local, trả partial/final.
  Một lượt gồm nạp model và xử lý mất 26,28 giây. Đây là phép kiểm luồng
  trên một mẫu, chưa phải benchmark độ chính xác hay độ trễ đại diện.
- PaddleOCR từ xa đọc đúng hai bảng giả lập tạo trong RAM, gồm bảng
  vòng ngực và bảng chỉ có vòng eo. Metadata ảnh được loại bỏ và vùng
  trong suốt được ghép lên nền trắng trước khi gửi.
- Chrome 390×844 chạy tìm kiếm và đổi màu ở frontend mock. Chợ Mây chạy
  thử size, so sánh, phiếu mua, xác nhận và xem bảng size gốc.
  Các lượt kiểm này không ghi nhận ngoại lệ JavaScript.
- WooCommerce Store API công khai của cả ba nguồn được phép phản hồi trong
  lần đo ngày 02/12. Lấy mẫu được 32 offer POLIDO, 12 MYO, 12 ELLY, đều có
  ảnh, trong khoảng 1,54–3,23 giây cho từng nguồn. Đây là giới hạn lấy mẫu
  của adapter, chưa phải kích thước toàn bộ danh mục. Luồng API search,
  recheck và prepare được gọi cho một kết quả mỗi shop, với AI mock để tránh
  chuyển dữ liệu sản phẩm thật tới LLM. Tổng cả ship và độ vừa giữ chưa xác
  minh; cả ba phiếu chuẩn bị đều có can_pay=false khi thiếu phí ship.
  Dữ liệu sản phẩm thật chỉ ở RAM, báo cáo chỉ ghi thống kê và trạng thái.

## Các lỗi đã có hồi quy

- Phiếu Chợ Mây cũ bị từ chối khi giá/ship/ưu đãi thay đổi dù tổng giữ nguyên.
- Đóng WebSocket sau stop giải phóng phiên nhận âm thanh. Hủy Whisper dừng
  ở ranh giới đoạn và đóng generator; tác vụ native đang chạy giữ suất đến khi kết thúc.
- Khi Whisper nạp lần đầu, khóa nạp model không chặn thao tác cấp suất.
- Phản hồi OCR gửi nhỏ giọt bị đóng khi quá deadline; metadata số trang sai kiểu bị từ chối.
- Catalog thiếu xác nhận lựa chọn bắt buộc giữ tồn kho chưa xác minh.
- Bảng size không hữu hạn hoặc trùng nhãn giữ kết quả kiểm size chưa xác minh.
- Hai lượt lưu hồ sơ lần đầu đồng thời đều hoàn tất, giữ nguyên một payload đầy đủ.
- Ghi đè/xóa hồ sơ loại nội dung cũ trong trang SQLite đang dùng.
  Các phản hồi hồ sơ thành công có `Cache-Control: no-store`.

## Phần còn giới hạn

- Catalog thật đã được thử trực tiếp trên mẫu nhỏ của cả ba shop trong một
  lượt đo. Độ đầy đủ của danh mục, ảnh đúng mọi biến thể và khả dụng dài hạn
  chưa được xác minh. Dữ kiện về ship, ETA và bảng size vẫn chưa có qua adapter.
- Bảng quần/váy cần quy tắc eo theo danh mục được duyệt trong hợp đồng chung.
  OCR trích vòng eo được; kiểm độ vừa chính vẫn theo hợp đồng hiện hành.
- Hai tab dùng chung anon_id/intent cần snapshot riêng để so thay đổi chính xác.
  Đề xuất đã ghi ở `docs/tasks/codex-questions.md`.
- Frontend cần đường lùi phù hợp khi WebSocket trả lỗi dịch vụ có thể phục hồi.
  Luồng hiện có đường lùi cho lỗi kết nối và timeout.
- Quyền riêng tư SQLite được kiểm với journal DELETE và tệp DB hiện hành.
  Backup, snapshot ổ đĩa và WAL cấu hình ngoài ứng dụng cần chính sách riêng.
- Chưa có benchmark giọng nói người thật đa giọng/vùng miền.
- Bản công khai và tài liệu nộp thi chưa được xác minh trong lượt QA này.

Các thay đổi nằm trong nhánh backend để review. Chưa push, merge hoặc deploy.
