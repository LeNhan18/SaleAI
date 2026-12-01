# SaleAI Speech Lab

Trang thử hai model trên cùng đoạn ghi âm, tệp người dùng chọn hoặc câu mẫu.
Chạy local trên CPU với INT8 và hai luồng. Zipformer nhận từng đoạn 100 ms của
bản ghi đã hoàn tất và trả chữ dần. Whisper nhận cả đoạn. Bỏ chọn chế độ phát
lại theo thời gian thực để gửi các đoạn cho Zipformer nhanh nhất có thể.
Số đo loại trừ thời gian nạp model và phát lại. Âm thanh và bản chép của người
dùng chỉ nằm trong bộ nhớ. Server chỉ lắng nghe trên loopback.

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
