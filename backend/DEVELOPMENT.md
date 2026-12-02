# Chạy backend demo

## File requirements và phiên bản

Python phát triển được ghim ở `.python-version`: **3.12.13**. Image Linux
đã kiểm dùng Python **3.12.16**. Các phiên bản package đều dùng `==` trong:

| File | Phạm vi |
|---|---|
| `requirements.txt` | Tất cả extra, gồm speech, semantic, Paddle local và dev; có thư viện ML/CUDA lớn |
| `requirements-runtime.txt` | API text, Qwen qua HTTP, OCR từ xa, Uvicorn/WebSocket |
| `requirements-dev.txt` | Môi trường test và phát triển, không kèm model local |
| `requirements-voice.txt` | Runtime và VietNote Zipformer INT8 CPU, không cài Whisper |
| `versions.json` | Python, Node/npm, frontend, model/revision đã biết và phạm vi kiểm chứng |

Từ thư mục `backend`, dựng môi trường test đã kiểm 593 test:

```powershell
uv venv
uv pip install -r requirements-dev.txt -e .
```

Runtime nhẹ dùng `uv pip install -r requirements-runtime.txt -e .`.
Muốn toàn bộ thư viện tùy chọn dùng `requirements.txt`; profile này đã
kiểm resolver/dry-run, chưa cài và chạy toàn bộ model local. Không cài
trọng số hoặc binary server Qwen từ requirements. Bản đầy đủ có thêm
PaddlePaddle CPU cho adapter local; không cần gói này khi dùng OCR API.
Các phiên bản engine/weights không lấy được được ghi `null`, không suy đoán.

Tạo lại danh sách đầy đủ khi chủ động nâng thư viện:

```powershell
uv pip compile pyproject.toml --all-extras --python-version 3.12.13 --universal --output-file requirements.txt
```

## Cài từ source

Cài từ source bằng `uv pip install -e ".[dev]"` trong thư mục `backend`.
Package discovery chỉ lấy `saleai`; Speech Lab chạy riêng theo README của
nó. Prompt và các file tĩnh Chợ Mây được khai báo là package data để có
trong wheel. Catalog JSON vẫn nằm ngoài package ở `data/catalog`; quy
trình demo khuyến nghị editable và giữ cấu trúc repo. Nếu tự cài wheel,
cần cung cấp catalog riêng qua `CATALOG_DIR` và cấu hình `DB_PATH` ghi được.

API giới hạn thân request thông thường ở 64 KiB và trả HTTP 413 khi vượt
ngưỡng, kể cả khi client gửi theo từng chunk. Luồng tải âm thanh và ảnh bảng
size dùng giới hạn multipart riêng, lần lượt là 10 MiB và 5 MiB cho tệp.
JSON và multipart có deadline tuyệt đối 10 giây để nhận hết body. Gửi nhỏ
giọt vẫn dùng chung deadline; quá hạn trả HTTP 408 và đóng kết nối HTTP.
Multipart dọn các file RAM đã tạo khi hết hạn. Deadline này chỉ giới hạn
bước nhận body, không hủy tác vụ Qwen, OCR hoặc STT sau khi nhận đủ dữ liệu.

## Giải thích size ở Chợ Mây

Trong Chợ Mây, thử size có mục “Vì sao chọn size này?” để xem kết quả từng
size của shop. API nội bộ `/demo-store/api/fit` trả thêm `size_checks`, gồm
`size`, `fit_check`, `stock` và `recommended`. Cờ recommended chỉ nói gợi ý
theo số đo; tồn kho được đối chiếu riêng. Chỉ có nút áp dụng khi cả độ vừa
và tồn kho đều đạt. Dữ kiện thiếu giữ chưa xác minh; đổi số đo hoặc đóng
hộp thoại xóa bảng kết quả. Phần này không đổi hợp đồng API `/shop/*`.

## Truyền âm thanh trong lúc ghi

`WS /shop/transcribe/stream` nhận các blob liên tiếp từ cùng một
`MediaRecorder` WebM/Opus hoặc Ogg/Opus. Client gửi blob khoảng mỗi giây và
gửi `{"type":"stop"}` sau blob cuối khi người dùng bấm dừng. Server gửi `partial`
để hiển thị tạm và `final` để người dùng rà lại trước khi gửi intent. Mic, socket
hoặc trình duyệt lỗi thì giao diện có thể dùng `POST /shop/transcribe` với bản ghi.

Chạy local bằng nhóm phụ thuộc `dev`, cài thêm `voice` để thử model thật. Nếu
chạy Uvicorn trực tiếp, dùng `--ws-max-size 10485760 --ws-max-queue 4
--ws-per-message-deflate false --no-access-log`.
Origin của frontend dùng `CORS_ORIGINS`. SaleAI chỉ dùng VietNote Zipformer
INT8 CPU, hai luồng inference. Chế độ mock chỉ phát bản chép mẫu khi bật `DEMO_MODE=1`.

Để chạy STT thật, cài nhóm `voice` hoặc file `requirements-voice.txt`.
Nhóm `voice-zipformer` là alias tương thích cùng thư viện.
Đặt `STT_STREAM_PROVIDER=zipformer` và `ZIPFORMER_MODEL_DIR` trỏ tới thư mục có
`tokens.txt` và ba tệp `encoder.int8.onnx`, `decoder.int8.onnx`,
`joiner.int8.onnx` trong `streaming/int8`. Model phát chữ tạm khi nghe và tự
kết thúc sau khoảng lặng khi streaming. `POST /shop/transcribe` cũng dùng
Zipformer, nhưng đọc toàn bộ bản ghi thay vì dừng ở khoảng lặng đầu tiên.
Vì vậy frontend hiện đang tải file vẫn dùng đúng model nhanh này. Thiếu
trọng số trả lỗi an toàn, không đổi sang model khác hoặc tự tải trọng số.
Các khóa WHISPER_* cũ không còn điều khiển STT của ứng dụng. Speech Lab
riêng vẫn giữ hai model để đối chiếu lịch sử, không phải đường chạy SaleAI.

Đo một câu tiếng Việt trên CPU với cùng mẫu âm thanh và cách chia chunk.
Thời gian đến chữ tạm với Zipformer là 2,83 giây cho WebM và 1,38 giây cho
Ogg. Whisper INT8 hai luồng lần lượt là 19,17 và 15,59 giây. Zipformer
trên Chromium MediaRecorder hiện chữ tạm sau 1,06 giây và có bản cuối sau
6,22 giây với micro ảo. Các số này tính từ lúc bắt đầu gửi hoặc ghi âm
và dùng để kiểm tra luồng, chưa phải số liệu đại diện cho mọi câu nói.

## Đọc ảnh bảng size qua PaddleOCR từ xa

Cài nhóm phụ thuộc `ocr-remote` của backend. Bật `AI_MODE=live`,
`OCR_ENABLED=1` và `OCR_PROVIDER=2bsolu` trong tiến trình dùng để thử OCR.
Gửi một ảnh PNG/JPEG của bảng size tới `POST /shop/ocr/size-chart`
với trường `image` và `measure_type=garment` (số đo áo) hoặc `body`
(số đo cơ thể). Chế độ này gửi pixel ảnh đến `test-ai-ocr.2bsolu.com`.
SaleAI loại metadata và ghép vùng trong suốt lên nền trắng trước khi gửi.
Kết quả chỉ được dùng khi dịch vụ
đọc xong một trang và bộ phân tích xác định được cột số đo, đơn vị cm và từng size.
Đơn vị cm cần ghi ở từng cột có số đo hoặc trên dòng khai báo cho cả bảng,
ví dụ `Đơn vị: cm`. Bảng có đơn vị mâu thuẫn hoặc còn thiếu đơn vị trả 422 để
người dùng kiểm lại và nhập số đo thủ công.
Các bảng quần hoặc chân váy có thể chỉ ghi vòng eo. OCR cần ít nhất một
cột vòng ngực hoặc vòng eo có số đo ở mọi hàng. Cột thiếu được trả về `null`
trong dữ liệu đọc từ bảng.
Mặc định `OCR_PROVIDER=local`.

## Qwen3.5-9B trên llama.cpp

Khi llama.cpp chỉ lắng nghe ở `127.0.0.1:8000` của máy GPU, mở một cửa sổ PowerShell trên máy chạy SaleAI. Thay `<ssh-host>` bằng tên máy đã cấu hình trong SSH, rồi giữ cửa sổ mở.

```powershell
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:18000:127.0.0.1:8000 <ssh-host>
```

Nếu cổng local mở nhưng `/v1/models` bị reset kết nối, kiểm tra trên máy GPU
bằng `ss -ltnp` và `pgrep -a llama-server`. Ngày 02/12 máy demo đổi sang
`--host 172.17.0.1 --port 8000`; đã xác nhận model `qwen3.5-9b` qua
`http://172.17.0.1:8000/v1/models` trên máy GPU. Khi địa chỉ này đang hoạt
động, thay đích chuyển tiếp bằng `-L 127.0.0.1:18000:172.17.0.1:8000`.
Đích chuyển tiếp cần khớp địa chỉ lắng nghe hiện tại của server.

Trong cửa sổ thứ hai, từ thư mục `backend`, xem mã model ở trường `data.id` rồi khởi chạy API.

```powershell
(Invoke-RestMethod http://127.0.0.1:18000/v1/models).data.id
$env:LLM_DISABLE_THINKING = '1'
$env:LLM_STRUCTURED_MODE = 'off'
$env:SALEAI_CATALOG = 'mock'
.\.venv\Scripts\python.exe -m saleai.run_live --base-url http://127.0.0.1:18000/v1 --model qwen3.5-9b --port 8013
```

Mở [Swagger local](http://127.0.0.1:8013/docs) và gửi một câu tới `POST /shop/intent`. Tùy chọn `LLM_DISABLE_THINKING=1` dành ngân sách token cho JSON đầu ra của Qwen. Giá trị mặc định `0` dùng cấu hình suy luận của máy chủ. Backend lấy cấu hình từ môi trường của tiến trình.

Khi lỗi kết nối với model, `POST /shop/intent` trả 502. Lần thử lại chỉ dùng
cho phản hồi model không hợp lệ và dùng thời gian còn lại của lượt phân tích.
Khi provider từ chối chế độ JSON có ràng buộc, lượt thử tiếp theo dùng JSON thường.

Transport LLM dùng `httpx` với deadline bao trùm kết nối, nhận header và
body, gồm cả phản hồi lỗi. Đây là phụ thuộc runtime để phản hồi gửi nhỏ
giọt không giữ request vượt thời hạn tổng. Redirect không được theo;
response bị giới hạn byte, lỗi được trả bằng thông báo an toàn. Fallback
JSON dùng thời gian còn lại của cùng lượt gọi. URL được kiểm chung lúc
khởi động và lúc gửi, gồm cổng hợp lệ và không có query/fragment.

`LLM_MAX_CONCURRENT` đặt số lượt LLM đồng thời trong mỗi process, mặc định 2
và tối thiểu 1. Intent và summary dùng chung các suất này. Khi bận, intent
trả 502 với thông báo thử lại; summary dùng template. Suất được giữ suốt
fallback và giải mã JSON, rồi giải phóng cả khi có lỗi. Giới hạn đếm request
phía client; tác vụ server đã nhận có thể còn chạy sau timeout của client.

## Chợ Mây — trang thương mại điện tử mô phỏng

Trong `E:\SaleAI-backend-codex\backend`, chạy bằng PowerShell:

```powershell
$env:AI_MODE = 'mock'
$env:SALEAI_CATALOG = 'mock'
$env:DEMO_MODE = '1'
$env:SALEAI_TODAY = '2026-12-04'
.\.venv\Scripts\python.exe -m uvicorn saleai.main:app --host 127.0.0.1 --port 8010 --no-access-log
```

Mở http://127.0.0.1:8010/demo-store/ để tìm sản phẩm, chọn màu/size,
kiểm tra đơn rồi xác nhận đơn mô phỏng. Không cần khóa API hay tài khoản sàn.
Catalog và drift dùng chung adapter với SaleAI trong cùng tiến trình.
Size do người dùng chọn, độ vừa vẫn chưa xác minh khi chưa có số đo.
Không lưu đơn, không thu tiền, không trừ tồn kho hoặc giữ hàng.
Phiếu mua chỉ có một sản phẩm, một biến thể mỗi lượt.

- Tìm theo tên, màu, chất liệu hoặc cửa hàng, có dấu hoặc không dấu.
  Nhiều từ tìm có thể nằm ở các vị trí khác nhau, ví dụ `xanh so mi`.
- Thẻ có dấu hiệu cần kiểm chứng hiển thị lời giải thích từ core về giá,
  số đánh giá hoặc nguồn liên kết. Trung vị giá tính trên toàn catalog trước
  khi lọc trang. Phiếu mua kiểm lại các dấu hiệu trên dữ kiện hiện tại.
- Chọn 2–3 biến thể để so sánh cùng size theo tổng cả ship, thời hạn đổi trả
  hoặc ngày giao. Khi ưu tiên giao sớm, hệ thống dùng ngày muộn nhất trong
  khoảng giao của từng món. Kết quả hiển thị tồn kho, dữ kiện thiếu và cảnh báo.
  Khi các món đều là sơ mi hoặc áo thun, chọn **Theo số đo cơ thể** để backend
  tìm size riêng của từng shop trước khi đối chiếu. Vòng ngực 92 cm, vai 44 cm,
  form vừa cho Oxford size L và Slim size XL. Bảng thiếu số đo cần kiểm tra
  giữ kết luận chưa xác minh. Đóng cửa sổ so sánh xóa số đo đã nhập.
- Mở **Thử size áo theo số đo** với sơ mi hoặc áo thun. Nhập vòng ngực, rộng
  vai nếu có và form áo. Chợ Mây đối chiếu bảng riêng của shop rồi kiểm tồn
  kho đúng màu. Thử vòng ngực 92 cm, vai 44 cm, form vừa với Oxford xanh nhạt
  và Slim trắng để thấy size L và XL. Phiếu mua kiểm lại size đã chọn nếu
  có số đo. Số đo chỉ dùng trong hộp chi tiết đang mở.
- Mở **Bảng size của shop** để xem các số đo gốc và loại bảng cơ thể hoặc
  trang phục. Cột thiếu ở một hàng ghi chưa có; sản phẩm thiếu toàn bộ bảng
  hiển thị thông báo để người mua kiểm lại với shop.
- Mở [Phối đồ](http://127.0.0.1:8010/demo-store/outfit) để chọn size áo,
  size quần và ngân sách chung. Tổng gồm hai phí giao riêng và giảm giá đã xác
  minh. Voucher MoMo được kiểm tra khi mở từng món.

Phiếu mua và màn so sánh hiển thị phần ưu đãi được áp dụng. Backend trừ
giảm giá trước, sau đó áp voucher MoMo tối đa bằng phần còn phải trả.
Khi xác nhận, gửi lại `total_vnd` và `price_fingerprint` từ phiếu dưới tên
`expected_total_vnd` và `expected_price_fingerprint`. Nếu các khoản giá hiển
thị trên phiếu đã thay đổi, hệ thống yêu cầu kiểm tra lại kể cả khi tổng giữ nguyên.

Mở trực tiếp sản phẩm từ SaleAI bằng
`/demo-store/?offer_id=gio-oxford-xanhnhat` hoặc
`/demo-store/?product_id=gio-oxford` trên cùng backend.
Các URL `example.com` trong catalog giữ theo hợp đồng hiện hành; chưa tự đổi
nút mở link của frontend. Đề xuất nối nút demo đã ghi trong file câu hỏi Codex.

Để thử kiểm tra lại: xem phiếu Oxford xanh nhạt size L, gọi
`POST /shop/demo/drift` với
`{"offer_id":"gio-oxford-xanhnhat","price_vnd":419000}` qua Swagger rồi
xác nhận phiếu cũ. Hệ thống yêu cầu kiểm tra lại giá. Với
`{"offer_id":"gio-oxford-xanhnhat","stock_by_size":{"L":0}}`, xác nhận bị chặn.
Reset bằng `{"reset":true}`. Drift chỉ nằm trong RAM.

Trang và các API `/demo-store/api/catalog`, `/fit`, `/quote`, `/confirm` chỉ bật khi
`DEMO_MODE=1`, `AI_MODE=mock`, `SALEAI_CATALOG=mock`; cấu hình khác trả 404.
Đây là API nội bộ của cửa hàng demo, chưa thay đổi hợp đồng API SaleAI.

Xác minh ngày 01/12/2026: 182 test backend đạt, ruff và kiểm tra cú pháp JS
sạch; correctness-reviewer PASS. HTTP local trả 200 và catalog có 54 biến thể.
Kiểm giao diện bằng Chrome tự động bị policy chặn, chưa xác minh hiển thị
desktop/mobile bằng trình duyệt.

## Chuẩn bị mua trên Shopee và TikTok Shop

Chạy backend ở `AI_MODE=mock`, mở [Swagger UI](http://127.0.0.1:8000/docs)
và dùng `POST /shop/marketplaces/prepare`. Endpoint hoạt động cùng catalog demo
và catalog WooCommerce.

1. Gửi `{"category":"ao_so_mi","color":"xanh_nhat","budget_max_vnd":500000}`.
   Mở link Shopee theo từ khóa tương ứng hoặc dùng `search_term` để tìm trong
   tab Cửa hàng của TikTok.
2. Dùng Chia sẻ → Sao chép liên kết từ trang sản phẩm. Gửi lại request, bổ sung
   tối đa năm mục trong `candidates` gồm `url`, `price_vnd` và
   `shipping_fee_vnd`. Nhập tiền theo biến thể đã chọn. Bỏ trống số chưa biết
   bằng `null`, dùng `0` nếu sàn đã báo miễn phí giao hàng.
3. `recommended_index` là vị trí từ 0 trong `candidates` của phương án có
   tổng đã nhập thấp nhất trong ngân sách. Khi chưa có ngân sách, dùng tổng đã
   nhập thấp nhất. `null` nghĩa là chưa có phương án đủ dữ kiện và đạt trần.
   Mở `open_url` để kiểm tra lại biến thể, phí giao, ưu đãi và xác nhận đơn
   trên sàn.

`link_kind=shared_link` là link chia sẻ do sàn cung cấp. SaleAI giữ nguyên mã
chia sẻ và xử lý link cục bộ. Giá, phí ship và kết quả ngân sách chỉ phản ánh
số người dùng nhập. Tồn kho, size, hạn giao, ảnh và giá hiện tại cần kiểm tra
trên sàn. Luồng này hoạt động qua Swagger trong lúc chờ nối giao diện mua sắm.

## Mở danh mục thật

Trong PowerShell ở thư mục `backend` của nhánh backend:

```powershell
$env:SALEAI_CATALOG = 'live'
$env:AI_MODE = 'mock'
.\.venv\Scripts\python.exe -m uvicorn saleai.main:app --port 8000 --no-access-log
```

Chạy frontend ở nhánh frontend với `NEXT_PUBLIC_USE_MOCKS=0`. Thử “Tìm áo sơ mi
trắng dưới 500.000đ”, “Tìm áo thun dưới 350k” và “Tìm túi xách màu đen”.
Luồng AI mock ở cấu hình này hiểu câu tìm đơn giản bằng tiếng Việt. AI live
cần model đã cấu hình nếu muốn hiểu câu tự do.

SaleAI đọc WooCommerce Store API công khai từ POLIDO, MYO, ELLY. Mỗi lượt tìm
đọc một trang sản phẩm mỗi shop phù hợp và tối đa 32 SKU trong trang. Kết quả
gợi ý cần có ảnh và link mua từ shop. Recheck đọc lại SKU. Nguồn lỗi có cảnh báo.
Danh sách tìm kiếm được cache theo shop và bộ lọc tối đa 60 giây. Khi recheck
thấy một SKU đổi hoặc không còn, các mục cache liên quan được làm mới ở lượt
tìm kế tiếp. Kết quả tìm chạy chồng với recheck được thử đọc lại một lần.
Giá niêm yết vẫn hiển thị khi chưa có phí ship. Người dùng xem phí ship, ngày
giao, ưu đãi áp dụng và xác nhận đơn trên trang shop.

Worktree backend: `E:\SaleAI-backend-codex`, nhánh `feat/backend-codex`.
Workspace `E:\SaleAI` dành cho frontend đang làm đồng thời; không đổi nhánh ở đó.

```powershell
cd E:\SaleAI-backend-codex\backend
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.\.venv\Scripts\Activate.ps1
$env:AI_MODE="mock"
$env:SALEAI_TODAY="2026-12-04"
$env:DEMO_MODE="1"
python -m uvicorn saleai.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Chỉ tạo venv khi chưa có. Không đọc/tạo `.env`. SQLite tự tạo khi khởi động ở
`backend/.data/saleai.sqlite3`; `DB_PATH` có thể chỉ đến tệp riêng khi thử nghiệm.
`PUT /shop/profile` lưu hồ sơ; `temp_profile` chỉ ở request. DELETE xóa hồ sơ và
snapshot recheck trong RAM. Snapshot có TTL 5 phút, giới hạn 512 bản ghi; khi
không có snapshot trước đó, recheck vẫn kiểm dữ kiện hiện tại nhưng không có
baseline để liệt kê thay đổi. Không có `anon_id` thì không ghi snapshot dùng chung.
Mỗi kết nối SQLite bật `secure_delete=ON` để ghi đè nội dung bản ghi bị xóa
hoặc thay thế trong tệp dữ liệu đang dùng. Phản hồi hồ sơ thành công có
`Cache-Control: no-store`. Phạm vi kiểm thử là cơ sở dữ liệu SQLite mặc định
với journal DELETE. Bản sao lưu, lịch sử snapshot ổ đĩa và WAL cấu hình ngoài
ứng dụng cần có chính sách xóa riêng.

## Xác minh

Từ thư mục gốc, chạy `backend/.venv/Scripts/python.exe eval/run_demo_smoke.py
--base-url http://127.0.0.1:8015` để kiểm ca demo qua HTTP với Qwen thật.
Server cần dùng catalog mock và `SALEAI_TODAY=2026-12-04`. Thêm `--allow-mock`
khi kiểm server AI mock. Công cụ tạo UUID riêng, lưu hồ sơ hư cấu từ fixture,
kiểm tìm trắng, đổi xanh, giữ điều kiện cũ, recheck và chuẩn bị đơn mô phỏng.
So sánh cả giá, size, ETA và checks của kết quả cùng mẫu bị loại với fixture.
Cuối lượt thử xóa hồ sơ đã tạo tối đa ba lần và xác nhận GET trả 404. Stdout chỉ ghi
tên bước, trạng thái và thời gian. Exit 0 là đạt, 1 là lỗi trong luồng hoặc
dọn hồ sơ thất bại, 2 là cấu hình/health chưa hợp lệ. Không gọi drift hoặc
thay đổi catalog dùng chung.
Health xác minh chế độ live; mã model cần xác nhận riêng ở endpoint model
và cấu hình tiến trình đang kiểm.

```powershell
python -m pytest -q
ruff check .
ruff check ../eval
```

Test so sánh fixture frontend bao gồm offer, tiền, size, ETA, stock, score,
checks, reasons, thứ tự và gợi ý nới điều kiện; chỉ bỏ qua wording của
message/summary và timestamp kiểm tra thực tế. Test toàn luồng gọi intent →
search trắng → delta → search xanh → recheck, sau khi lưu hồ sơ demo.

Đã kiểm HTTP qua Uvicorn ở mock và ngày ghim: trắng 3 mẫu; xanh 2 mẫu
409.000đ/397.000đ sau voucher MoMo; tăng giá Oxford cho tổng 429.000đ và score 0,86.
Frontend chỉ hiển thị các giá trị API này; kiểm tsc/build bằng biến tiến trình
`NEXT_PUBLIC_USE_MOCKS=1` như quy định AGENTS.md. Chưa kiểm thao tác UI trên điện thoại.

Score hiệu chỉnh được người dùng chấp thuận: xem [SCORING.md](SCORING.md).
Eval 36 ca và cách chạy xem [eval/intent/README.md](../eval/intent/README.md).
Live intent/STT/summary được test bằng stub, chưa kiểm model thực. Chạy `/eval`
khi server live sẵn sàng theo quy trình của dự án; không dùng kết quả mock để
công bố độ chính xác model.

## Constrained decoding (mục 10)

Chỉ đường live dùng `LLM_STRUCTURED_MODE=guided_json` cho vLLM cũ hoặc
`LLM_STRUCTURED_MODE=structured_outputs` cho vLLM mới; mặc định `off` giữ đường
JSON schema đã có. `LLM_GUIDED_JSON=1` là bí danh bật guided_json khi chưa chọn mode.
Với urllib, trường của `extra_body` được ghép ở top-level payload HTTP.
Server trả 400/422 kèm lỗi tham số không hỗ trợ thì thử lại đúng một lần bằng
payload cũ, log một dòng cố định, không log phản hồi hay nội dung người dùng.
Validate Pydantic và retry của intent vẫn giữ nguyên.

Tham chiếu: https://docs.vllm.ai/en/stable/features/structured_outputs/

## So khớp phong cách (mục 12)

Tùy chọn `.[semantic]` thêm sentence-transformers để encode CPU. Mặc định tắt;
chỉ live với `SEMANTIC_MATCHING=1` mới dùng. Cần model
`sentence-transformers/all-MiniLM-L6-v2` đã có trong cache local. Không tự tải khi
đang xử lý request. Nếu thiếu thư viện/model hoặc encode lỗi thì bỏ qua im lặng;
lỗi được ghi nhớ đến khi khởi động lại để không nạp lặp gây chậm demo.

Model lazy-load ở `ai/`, orchestration ở `services/`; core/match chỉ tính cosine
thuần từ vector được truyền vào, ngưỡng cố định 0,6. Chỉ thêm lý do phong cách
khi chưa khớp chuỗi title/material; không đổi score, thứ tự, checks hoặc all_pass.
Test dùng encoder giả, không tải model thật; chất lượng tiếng Việt chưa đo.
API tham chiếu: https://sbert.net/docs/package_reference/sentence_transformer/model.html

## OCR bảng size (mục 13, thử nghiệm)

Các extra xử lý ảnh yêu cầu `Pillow>=13,<14` để nhận bản vá bảo mật thay
cho 12.3.0. Tham chiếu [advisory chính thức của Pillow](https://github.com/python-pillow/Pillow/security/advisories/GHSA-v9pv-5gc8-w2m6).
Upload chỉ cho phép bộ giải mã PNG hoặc JPEG ngay từ lần mở ảnh đầu,
không thử các plugin định dạng khác rồi mới loại bằng MIME. Kiểm audit
dependency là kiểm lỗ hổng đã công bố, không phải chứng nhận an toàn toàn hệ thống.

PNG bị giới hạn metadata ngay khi giải mã: 64 KiB cho mỗi chunk nén và
128 KiB tổng text, áp dụng một lần khi nạp module qua cấu hình Pillow
dùng chung. Giới hạn sẵn có chặt hơn được giữ lại. ICC profile nén lớn
hơn giới hạn cũng bị từ chối; khi gặp ảnh bảng size hợp lệ nhưng metadata
quá lớn, xuất lại ảnh đơn giản hoặc nhập bảng thủ công. Ảnh RGB trả về
không giữ metadata, kể cả nhánh ghép alpha lên nền trắng.

Hợp đồng người dùng đã duyệt, ghi trong `docs/tasks/codex-questions.md`:
`POST /shop/ocr/size-chart` nhận multipart `image` PNG/JPEG <=5MB và
`measure_type=garment|body` bắt buộc; trả SizeChart. Mặc định `OCR_ENABLED=0`
trả 404. Khi bật nhưng AI_MODE=mock, từ chối đọc ảnh bằng 422, không bịa bảng mẫu.

Live cần extra `.[paddle]`, runtime Paddle tương thích và hai model local:
`OCR_LAYOUT_MODEL_DIR` và `OCR_VL_MODEL_DIR`. Không tự tải trong request.
Provider dùng PaddleOCRVL v1.6 trên CPU, đưa ndarray trong RAM vào predict,
chỉ đọc một table block từ JSON; không gọi hàm lưu/print/render. Timeout HTTP
15 giây; inference đang chạy trong thread có thể kết thúc muộn hơn rồi giải phóng ảnh.
Một inference tại một thời điểm, request khác nhận lỗi an toàn và có thể nhập thủ công.

Ảnh giới hạn 4 triệu pixel, cạnh <=4096, một frame; kiểm format bằng Pillow.
Multipart có ngưỡng spool cao hơn tổng request bị chặn nên không ghi ảnh xuống đĩa.
Parser thuần ở core hỗ trợ bảng Markdown/plain và HTML không gộp ô: Size,
Ngực/Vòng ngực, Vai, Dài, Eo (có/không dấu); phải nêu cm rõ ràng. Không đổi
inch, không nhân đôi ngang ngực, không chọn số từ khoảng 98–104 hoặc sửa OCR 1O4.
Thiếu dữ kiện, nhiều bảng, số mơ hồ, size trùng đều trả 422; OCR thiếu/lỗi trả 502.
API chỉ trả bảng trích xuất để người dùng kiểm tra/xác nhận, không tự lưu hoặc
thay chart trong catalog và không tạo check pass từ ảnh. Chưa đo độ đúng model thật.

Pillow thêm vào dev để kiểm upload thật, ảnh lỗi/pixel và không spool ra đĩa;
runtime production OCR đã có Pillow trong extra paddle. Không cài Paddle/GPU trong test.
Tham chiếu: https://paddlepaddle.github.io/PaddleOCR/main/en/version3.x/pipeline_usage/PaddleOCR-VL.html

## Kiểm tra sau mục 9–13 (30/11/2026)

- 116 test pass; ruff backend và eval sạch. Các mục chạm core đã qua correctness-reviewer;
  AI/upload qua security-reviewer. Không chạy model/GPU thật trong test.
- Judge: 24/24 câu sai bị chặn, 0/24 câu đúng bị chặn oan trong bộ ca cố định.
- HTTP Uvicorn mock/ngày ghim 04/12 khớp snapshot fixture mới: Oxford 409.000đ,
  drift 429.000đ; Linen 397.000đ, chênh 12.000đ; stock fail và xóa hồ sơ chạy đúng.
- Frontend nguồn hiện tại từ E:/SaleAI: tsc sạch; build ở workspace chung bị khóa
  `.next/trace`, nên build và tsc trên bản sao nguồn riêng (bỏ mọi file env) đã sạch.
  Không sửa frontend hoặc dừng tiến trình giữ lock. Chưa kiểm thao tác UI trên điện thoại.

## Chạy production

Build từ thư mục gốc repo (cần `data/catalog`), không kèm giọng nói/OCR (cài `[voice]`/`[paddle]` riêng khi có GPU):

```bash
docker build -f backend/Dockerfile -t saleai-backend .
docker run -d --name saleai -p 8000:8000 -v saleai-data:/data \
  -e AI_MODE=live -e SALEAI_CATALOG=live -e LLM_BASE_URL=... -e LLM_MODEL_NAME=... -e LLM_API_KEY=... \
  saleai-backend
```

Hoặc không dùng Docker: `uvicorn saleai.main:app --host 0.0.0.0 --port 8000 --no-access-log`.
Luôn dùng `--no-access-log` vì `anon_id` nằm trong query của `GET/DELETE /shop/profile`.
Hồ sơ SQLite nằm ở `DB_PATH` (image đặt `/data/saleai.sqlite3`); gắn volume để không mất khi đổi container.
Biến môi trường chỉ đặt trong tiến trình/nền tảng deploy, không commit, không ghi giá trị bí mật vào tài liệu.

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `AI_MODE` | `mock` hoặc `live`; bản công khai dùng `live` | `mock` |
| `LLM_BASE_URL` | URL API tương thích OpenAI, kết thúc bằng `/v1` | rỗng |
| `LLM_MODEL_NAME` | tên model ở `LLM_BASE_URL` | `qwen2.5-7b` |
| `LLM_MAX_CONCURRENT` | số lượt LLM đồng thời mỗi process, đọc khi khởi động | `2` |
| `LLM_API_KEY` | khoá API (bí mật) | rỗng |
| `LLM_STRUCTURED_MODE` | `off`, `guided_json` hoặc `structured_outputs` | `off` |
| `SALEAI_CATALOG` | `mock` (hư cấu) hoặc `live` (POLIDO/MYO/ELLY) | `mock` |
| `CATALOG_DIR` | thư mục catalog hư cấu | `/app/data/catalog` |
| `DB_PATH` | tệp SQLite hồ sơ, đặt trên ổ bền | `/data/saleai.sqlite3` (image) |
| `DEMO_MODE` | `1` bật `/shop/demo/drift` và giọng nói mẫu; **không bật ở bản công khai** | `0` |
| `SALEAI_TODAY` | ghim ngày `YYYY-MM-DD` khi quay demo; để trống khi chạy thật | trống |
| `CORS_ORIGINS` | origin frontend chính xác, cách nhau bằng dấu phẩy (vd `https://saleai.vercel.app`); khi đặt thì chỉ cho các origin này, bỏ localhost/LAN, không credentials | trống (chế độ dev) |
| `FORWARDED_ALLOW_IPS` | IP/dải của reverse proxy được tin `X-Forwarded-For` (uvicorn `--proxy-headers`); **không dùng `*`** | `127.0.0.1` |
| `RATE_LIMIT_PER_MINUTE` | lượt/phút/khoá (IP + `anon_id`); theo IP riêng gấp 4; `0` tắt | `30` |
| `STT_MAX_CONCURRENT` | số lượt chuyển giọng nói chạy cùng lúc, quá thì 503 | `2` |
| `STT_STREAM_PROVIDER`, `ZIPFORMER_MODEL_DIR` | VietNote Zipformer cho upload và streaming | `zipformer`, cần thư mục trọng số |
| `WHISPER_MODEL`, `WHISPER_DEVICE` | khóa cũ giữ tương thích; không dùng trong STT SaleAI | bỏ qua |
| `SEMANTIC_MATCHING` | `1` bật lý do phong cách bằng embedding (cần `[semantic]`) | `0` |
| `OCR_ENABLED`, `OCR_LAYOUT_MODEL_DIR`, `OCR_VL_MODEL_DIR` | đọc ảnh bảng size (cần `[paddle]`) | `0`, rỗng |

Giới hạn tần suất dùng IP của kết nối. Sau reverse proxy, đặt `FORWARDED_ALLOW_IPS` đúng IP/dải của proxy để uvicorn
lấy IP thật của người dùng; code không tự đọc `X-Forwarded-For`. Nếu để mặc định thì mọi người dùng chung IP của proxy. Bộ đếm nằm trong bộ nhớ, chạy một tiến trình (một worker).
