# SaleAI Speech Lab

Trang thử hai model trên cùng đoạn ghi âm, tệp người dùng chọn hoặc câu mẫu.
Chạy local trên CPU với INT8 và hai luồng. Khi cấp quyền micro, Zipformer
nhận các đoạn PCM trong lúc nói và hiển thị chữ tạm. Nhấn dừng để nhận
kết quả cuối của Zipformer và chạy Whisper trên cùng đoạn, tối đa 30 giây.
Tệp và câu mẫu hỗ trợ phát lại theo thời gian thực để so độ trễ. Âm thanh
và bản chép chỉ nằm trong bộ nhớ. Server lắng nghe trên loopback.

Body âm thanh có thời hạn tải lên 10 giây, kể cả khi dữ liệu tiếp tục đến
nhỏ giọt. Quá hạn trả HTTP 408 và giải phóng khóa xử lý. Bản ghi hợp lệ
có thể dài tối đa 30 giây. Phiên micro khác giữ nguyên nếu một lượt tải
thiếu token hoặc sai token bị timeout trước khi xác minh phiên.

Chuẩn bị Python 3.12 trong venv riêng. Hai runtime dưới đây cần để chạy trọng số
ONNX và CTranslate2. PyAV 16.1.0 khớp với bản faster-whisper đã thử:

```powershell
uv venv --python 3.12 "$env:TEMP/saleai-speech-venv"
$speechPython = "$env:TEMP/saleai-speech-venv/Scripts/python.exe"
uv pip install --python $speechPython "sherpa-onnx==2.0.3" "faster-whisper==1.2.1" "av==16.1.0"
```

Dùng trọng số sẵn có của hai model. Thư mục Zipformer phải có `tokens.txt`
và ba tệp ONNX trong `streaming/int8`. Whisper mặc định dùng `turbo` trong
cache. Có thể truyền một đường dẫn trọng số CTranslate2 qua `--whisper`.
Tham số `--samples` tùy chọn, dùng thư mục có các mẫu thử sẵn
`gtts-vi-0.wav` và `gtts-vi-4.wav`.

```powershell
& $speechPython backend/speech_demo/server.py --zip-dir 'C:/duong-dan/zipformer' --port 8012
```

Mở http://127.0.0.1:8012/. Trọng số và điều khoản sử dụng có trên model card
[VietNote Zipformer](https://huggingface.co/Kaisye/VietNote-Zipformer-78M-Streaming)
và [Whisper Turbo](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo).

Để đo trên cùng bộ WAV đã có, chạy từ gốc repo bằng Python có `httpx`:

```powershell
backend/.venv/Scripts/python.exe eval/run_speech_eval.py --manifest 'C:/duong-dan/audio/manifest.json'
```

Manifest là mảng JSON gồm các object `wav` (đường dẫn tương đối trong thư
mục manifest) và `text` (câu chuẩn). WAV cần PCM mono 16-bit, 16 kHz, tối đa
30 giây. Công cụ chỉ đọc mẫu sẵn có, giữ bản nhận dạng trong RAM và xuất
số lỗi, thời gian, hash manifest/audio; không ghi âm thanh hoặc bản chép.

`syer_percent` là tổng khoảng cách chỉnh sửa chia tổng đơn vị cách nhau
bởi dấu cách, sau chuẩn hóa NFC, chữ thường, dấu phân nhóm hàng nghìn hợp
lệ, một tập số nguyên cố định của demo và dấu câu. Đây là phép đo gần đúng
âm tiết tiếng Việt, có thể vượt 100%; cách viết số ngoài tập chuẩn hóa và
từ tiếng Anh vẫn ảnh hưởng kết quả. `processing_ratio` là thời gian compute
chia thời lượng audio, chưa gồm ghi âm, upload, nạp model hoặc chờ khóa.
`status=pass` chỉ xác nhận đo hoàn tất, chưa đặt ngưỡng chất lượng.

Endpoint `/compare/fast` nhận cả WAV rồi chạy hai model. Hãy ghi rõ trạng
thái đã nạp model, cấu hình beam/threads và nguồn mẫu khi so kết quả; phép
đo này chưa đại diện độ trễ chữ đầu từ micro hoặc giọng người thật.
