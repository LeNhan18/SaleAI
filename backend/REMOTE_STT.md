# STT realtime qua domain riêng

Backend hỗ trợ `STT_STREAM_PROVIDER=remote`. Cài `requirements-voice-remote.txt`
hoặc extra `voice-remote`; không cần Sherpa, Numpy hoặc trọng số STT trên máy
SaleAI. Model VietNote chạy tại dịch vụ bên ngoài. Đặt trong tiến trình:

```powershell
$env:AI_MODE = 'live'
$env:STT_STREAM_PROVIDER = 'remote'
$env:STT_REMOTE_BASE_URL = 'https://test-ai-ocr.2bsolu.com'
```

`STT_REMOTE_BASE_URL` là domain gốc, không thêm `/api/stt`. Khi dịch vụ dùng
header `X-API-Key`, cấu hình thêm `STT_API_KEY` ở backend; không gửi key xuống
frontend. Dịch vụ tại thời điểm thử không yêu cầu key. URL HTTPS không có
query/fragment/userinfo; HTTP chỉ cho phép loopback để kiểm thử nội bộ.

API frontend giữ nguyên. `POST /shop/transcribe` chuyển WebM/Ogg/WAV/M4A
sang WAV PCM16 mono 16 kHz trong RAM rồi gọi `/api/stt/transcribe`.
`WS /shop/transcribe/stream` giải mã các chunk MediaRecorder thành float32
little-endian mono 16 kHz rồi gửi qua WSS tới `/api/stt/stream`, chuyển tiếp
partial/final về frontend. Không theo redirect HTTP/WSS và không ghi frame
audio hoặc transcript vào log. Giới hạn SaleAI vẫn là 60 giây / 10 MiB.

Upstream hiện chốt đoạn theo khoảng lặng và không xử lý lệnh JSON stop
của SaleAI. Khi frontend kết thúc bản ghi, backend thêm 1,5 giây PCM im lặng
để chốt phần cuối. `duration_ms` chỉ tính mẫu đầu vào, không tính phần đệm.
Ngắt kết nối sẽ hủy bộ đệm, đóng socket upstream và đánh thức decoder đang
chờ dữ liệu. File tải lên đọc hết bản ghi; streaming chốt ở final đầu tiên.

Đã thử live qua API SaleAI với WebM và M4A trong RAM: HTTP 200, có transcript.
WebM chia chunk 900 ms trả 8 partial và 1 final, partial đầu khoảng 1,03 giây
và xuất hiện trước khi gửi stop. Đây là một mẫu tổng hợp 5,4 giây, chưa phải
chỉ số đại diện mọi thiết bị/giọng nói. Pytest dùng upstream giả lập.

Frontend nhánh `feat/frontend-agy` tại snapshot `775f562` đã có client WSS;
`main` tại snapshot `ea1e066` còn dùng upload sau khi ghi. Cần tích hợp frontend đó để website hiển thị chữ realtime.
Cập nhật backend riêng không tự biến UI upload thành UI streaming.
