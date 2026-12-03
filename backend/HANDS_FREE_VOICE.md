# Hội thoại tự động và sửa nhận dạng nhanh

Người dùng chọn **Bật hội thoại tự động** một lần và cấp quyền micro. Mỗi
lượt sau chỉ cần nói rồi ngưng khoảng 750 ms: frontend chốt bản ghi, nhận
transcript cuối, phân tích và tìm sản phẩm, sau đó tiếp tục nghe. Tiếng động
ngắn dưới 180 ms không đủ để xác nhận một lượt nói.

Frontend giữ một MediaStream trong phiên. Khi xử lý hoặc đọc kết quả, track
được tạm tắt; không thu lại lời AI. Im lặng không gửi STT hoặc intent. Bản
ghi im lặng được làm mới trong RAM mỗi 10 giây để giữ bộ đệm hữu hạn và
không làm mất header container. Giới hạn mỗi lượt vẫn là 60 giây/10 MiB.
Mỗi final chỉ được submit một lần; parse đã có được truyền vào workspace
để không phân tích LLM lần nữa.

**Dừng hội thoại**, Escape, chuyển sang gõ, chuyển tab, pagehide, unmount
hoặc lỗi sẽ dừng luồng phù hợp và giải phóng mic. Request/generation được
kiểm trước khi dùng kết quả giọng nói: câu cũ không được ghi đè điều kiện
mà người dùng vừa sửa bằng chip. Khi workspace xử lý chính câu đang nói,
generation của request đó không tự hủy lượt hợp lệ.

## Sửa lỗi mà không thêm một lượt LLM

`saleai/core/transcript.py` chuẩn hóa Unicode NFC, khoảng trắng và alias
hẹp như “áo xơ mi” thành “áo sơ mi”. Không đổi số tiền, số đo, size, ngày,
phủ định hoặc lựa chọn. Quy tắc dùng chung cho upload, partial/final và
đầu vào intent; không ghi transcript hay audio vào log/đĩa.

Prompt intent **v9** hiểu lỗi ASR theo ngữ cảnh trong chính lượt trả JSON
hiện có. Yêu cầu mới thiếu dữ kiện giữ thiếu; delta chỉ đổi điều kiện được
nhắc và giữ điều kiện cũ. Gợi ý ngữ cảnh vẫn được đánh dấu inferred. Model
trả `unset` trùng bị core từ chối trước khi thay đổi intent, sau đó dùng
cơ chế retry có sẵn. Lớp này không bảo đảm hiểu đúng mọi cách nói; người
dùng vẫn có thể dừng để sửa transcript/điều kiện hoặc trả lời câu hỏi làm rõ.

## Tích hợp và vận hành

Cần frontend có HandsFreeVoice trên `feat/frontend-agy` và backend có
remote STT cùng chuẩn hóa transcript trên `feat/backend-codex`. Cấu hình
dịch vụ ở [REMOTE_STT.md](REMOTE_STT.md). Không cần model sửa câu riêng hoặc
thư viện VAD mới. STT dùng HTTPS/WSS; LLM vẫn có thể dùng Tailscale.

Nút bật lần đầu là cần thiết để người dùng chủ động cấp quyền micro.
Đọc kết quả bằng giọng Việt tùy thuộc voice mà trình duyệt hỗ trợ; vòng
nghe vẫn tiếp tục khi không có TTS. VAD theo RMS cần thử trên mic và độ ồn
thực tế; các ngưỡng trên là cấu hình hiện tại, không phải bảo đảm cho mọi
thiết bị hoặc giọng nói.

## Kiểm chứng

- Backend: 703 test mock và Ruff đạt, gồm giữ số/size/phủ định, STT chung,
  intent một lượt gọi, từ chối unset trùng và retry không làm mất ngân sách.
- Model Qwen3.5-9B thật, prompt v9: 13 ca văn bản mô phỏng ASR đều đạt các
  trường được chấm, 5/5 delta giữ đúng trường cũ; không lỗi request. Lượt đo
  cuối có p50 972 ms, p90 khoảng 1,39 giây cho bước hiểu intent, chưa gồm STT/search.
- Frontend: kiểm tra VAD và deferred-promise/context, TypeScript và mock
  build đạt. Browser với tín hiệu tổng hợp trong RAM: im lặng không submit,
  hai lượt tự động chỉ cấp mic một lần; dừng giải phóng track, không có lỗi
  JavaScript và localStorage chỉ có anon_id.

Các số đo model chỉ áp dụng bộ 13 ca nhỏ này. Pytest/browser mock không phải
chứng minh nhận dạng chính xác trên giọng người thật hoặc mọi môi trường.
