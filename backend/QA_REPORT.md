# Kiểm chứng SaleAI ngày 02/12/2026

## Kiểm bản public theo URL người dùng cung cấp

Frontend `https://sale-ai.devt.dpdns.org/` trả 200 và gọi backend
`https://sale-ai-api.devt.dpdns.org`. `/health` của API trả 200 với
`ai_mode=mock`; OpenAPI trả 200. CORS cho origin frontend trả 200 và đúng
allow-origin. Đây là cấu hình public quan sát được, khác runtime live local.

POST intent/search hoạt động qua HTTP nhưng kết quả có source
`mock_catalog`, mẫu API không có image_url. Trình duyệt Chrome 390×844
thử gợi ý sẵn và xác nhận: search trả 200, bốn article được render, không
có img trong vùng kết quả, SVG minh họa vẫn xuất hiện; không có lỗi JS.
WSS kết nối được nhưng trả frame error thông báo chế độ thử không nhận
giọng nói. Chưa gửi audio hoặc đặt đơn/thanh toán.

Kết luận bản public hiện chưa đạt mục tiêu Qwen + sản phẩm/ảnh + speech
thật. Cần đổi cấu hình môi trường backend public sang AI_MODE=live và
SALEAI_CATALOG=live, xác minh đường nối LLM và model STT trên chính máy
phục vụ, rồi kiểm lại sau khi chủ triển khai restart. Lượt này chỉ kiểm
read/search, không sửa env hoặc restart/deploy trên server.

Bản backend được kiểm bằng pytest là `8f9ac42` trên `feat/backend-codex`.
Frontend được kiểm là `775f562` trên `feat/frontend-agy`.
Các phép đo model dưới đây là những lượt chạy riêng trong phiên làm việc.

## Kiểm tra tự động

| Phạm vi | Kết quả |
|---|---|
| Backend `AI_MODE=mock`, `python -m pytest -q` | 615 test đạt |
| Backend `ruff check .`, `git diff --check` | Đạt |
| Speech Lab `unittest speech_demo.test_live` | 6 test HTTP đạt |
| Công cụ so speech `unittest eval.test_speech_eval` | 11 test đạt |
| Frontend `npx tsc --noEmit`, `npm run build` | Đạt trong bản sao sạch dùng mock |
| Intent Qwen thật | 36/36 ca chính đạt |
| Intent trên văn bản ASR mô phỏng | Lượt mới nhất 13/13 đạt; xem lỗi ở lượt trước bên dưới |
| Nhãn yêu cầu rõ ràng và xác nhận nhiều lượt | 9/9 ca đạt |
| Judge đối nghịch | Chặn 33/33 ca sai, chấp nhận các ca đối chứng hợp lệ |
| Demo HTTP bằng mock và bằng Qwen thật | Đạt 8 bước, dọn hồ sơ thử đạt |
| API nguồn thật POLIDO, MYO, ELLY | Cả ba phản hồi, search/recheck/prepare đạt trên mẫu thử |
| Docker build check và build image Linux | Đạt |
| Container Linux mock và Qwen thật | Cả hai đạt ca demo HTTP 8 bước, dọn hồ sơ đạt |
| Cài editable từ source sạch trong venv Python 3.12 mới | Đạt; 504 test mock đạt |
| Cài nguồn mới chỉ phụ thuộc nền, không extra | Health, intent, search và Chợ Mây đạt; không có Pillow |
| Audit dependency sau nâng Pillow 13.0.0 | 29 package backend và 29 package speech chưa có advisory đã biết; xem phạm vi bên dưới |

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
- Sau bản sửa metadata PNG, API local từ chối ảnh nhỏ có metadata nén
  vượt giới hạn với HTTP 422; bảng size giả lập ba hàng vẫn đọc qua
  PaddleOCR từ xa và trả HTTP 200. Demo Qwen thật tám bước đạt sau khi
  khởi động lại API, hồ sơ thử đã xóa. Không tạo file ảnh hoặc log OCR text.
- Deadline body JSON/multipart đã qua 10 ca hồi quy, kiểm timeout tuyệt
  đối khi gửi nhỏ giọt, dọn spool RAM và giữ xử lý model sau chunk cuối.
  Review độc lập kiểm thêm CORS, disconnect và cancellation. Sau khi
  khởi động lại API với bản sửa, demo Qwen thật tám bước đạt và xóa hồ sơ
  thử thành công. Deadline nhận body là 10 giây, timeout trả 408 và đóng
  kết nối HTTP; không áp vào inference sau khi nhận đủ body.
  Probe TCP thực tế nhận 408 và EOF sau 10,05 giây khi chỉ gửi một phần
  JSON; request health trên kết nối mới tiếp tục trả 200.
- Chrome 390×844 chạy tìm kiếm và đổi màu ở frontend mock. Chợ Mây chạy
  thử size, so sánh, phiếu mua, xác nhận và xem bảng size gốc.
  Các lượt kiểm này không ghi nhận ngoại lệ JavaScript.
- Chợ Mây có bảng “Vì sao chọn size này?” hiển thị từng size với độ vừa
  và tồn kho do core tính. Unit test giữ biên số đo, bảng body không cộng
  độ dư, thiếu vai chưa xác minh, nhãn trùng không gợi ý sai. Chrome
  390×844 xác nhận ba dòng mỗi bảng khớp API: Oxford L còn hàng, Slim XL
  phù hợp số đo nhưng hết hàng. Đổi số đo/đóng hộp xóa bằng chứng cũ.
  Phép kiểm đầu tìm lỗi tràn hộp thoại do bảng rộng; sau sửa grid min-width
  đã kiểm lại không tràn. Không ghi số đo vào localStorage hoặc log số đo.
- So sánh áo theo số đo tại Chợ Mây đã chạy trên Chrome 390×844. Cùng
  ngực 92 cm, vai 44 cm, Oxford dùng L còn hàng; Slim dùng XL hết hàng.
  Thay số đo xóa kết luận cũ; đóng hộp xóa số đo. Thiếu bảng hoặc vai cần
  kiểm giữ kết luận chưa xác minh. Cách so sánh cùng size thủ công vẫn có
  test hồi quy. Chức năng dùng vòng ngực cho sơ mi và áo thun.
- Thẻ Chợ Mây hiển thị nguyên lời giải thích trust từ core trên catalog
  đang xem. Chrome 390×844 đã kiểm cảnh báo khớp API và phiếu mua, sản phẩm
  thường không có cảnh báo và bố cục không tràn. API dùng trung vị toàn
  catalog, giữ trạng thái unverified cho dấu hiệu cần kiểm chứng.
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
- Delta có khóa vừa đặt vừa xóa bị từ chối trước khi áp dụng, gồm đường
  tương thích khi chưa có current. Đường này dùng lại hàm áp delta của core.
- JSON lồng quá sâu từ WooCommerce được cô lập thành nguồn chưa khả dụng,
  không làm hỏng toàn bộ tìm kiếm. Có test phản hồi 40 KB lồng sâu.
- Client LLM giới hạn đồng thời mỗi process bằng LLM_MAX_CONCURRENT, mặc
  định 2, giữ suất suốt fallback và giải mã JSON. Test kiểm giải phóng khi
  thành công/lỗi và intent bận không thử model lần hai. Thử ba lời gọi thật
  đồng thời cho hai lượt đạt, một lượt bận trong 0,01 ms; lượt tiếp theo đạt.
  Intent và summary dùng chung suất. Intent bận trả HTTP 502, summary dùng
  template. Giới hạn này đếm request client, không bảo đảm hủy job server
  đã bắt đầu khi timeout.
- Đóng WebSocket sau stop giải phóng phiên nhận âm thanh. Hủy Whisper dừng
  ở ranh giới đoạn và đóng generator; tác vụ native đang chạy giữ suất đến khi kết thúc.
- Speech Lab có deadline tải body 10 giây, bổ sung cho timeout socket
  15 giây không hoạt động. Gửi nhỏ giọt vượt deadline trả 408, đóng kết nối
  và giải phóng khóa model. Timeout trước xác minh token giữ nguyên phiên
  micro khác. Bản ghi vẫn được nhận tới giới hạn 30 giây âm thanh.
- Khi Whisper nạp lần đầu, khóa nạp model không chặn thao tác cấp suất.
- Phản hồi OCR gửi nhỏ giọt bị đóng khi quá deadline; metadata số trang sai kiểu bị từ chối.
- Catalog thiếu xác nhận lựa chọn bắt buộc giữ tồn kho chưa xác minh.
- Bảng size không hữu hạn hoặc trùng nhãn giữ kết quả kiểm size chưa xác minh.
- Hai lượt lưu hồ sơ lần đầu đồng thời đều hoàn tất, giữ nguyên một payload đầy đủ.
- Ghi đè/xóa hồ sơ loại nội dung cũ trong trang SQLite đang dùng.
  Các phản hồi hồ sơ thành công có `Cache-Control: no-store`.
- Xóa hồ sơ trong lúc tìm kiếm/recheck còn chạy ngăn lượt cũ tái tạo
  snapshot hoặc ghi đè snapshot mới. Mã thế hệ riêng từng anon_id được
  giới hạn cùng mức 512 của cache. Invalidation này thuộc từng process;
  response và đối tượng profile đang xử lý vẫn đi hết vòng đời request.

## Đo bổ sung speech trên bản ghi tổng hợp

Audio WebM được chuyển mã trong RAM từ mẫu gTTS đã chuẩn bị trước đó.
Mỗi lượt đưa toàn bộ audio vào bộ đệm rồi gọi pipeline hiện tại. Thời gian
bắt đầu tại `recognize()`, gồm khởi tạo model ở lượt đầu nhưng không gồm
ghi âm và truyền mạng. Cấu hình inference hai luồng CPU cho mỗi model.

Trong lượt đầu, mẫu 0 mất 5,28 giây với Zipformer và 23,52 giây với Whisper.
Mẫu 1 khi model đã nạp mất lần lượt 0,24 và 17,89 giây. Cả hai mẫu cho cùng
bảy trường intent khi Qwen phân tích câu gốc và câu đã nhận dạng với một
ngữ cảnh cố định. Đây là đồng thuận qua Qwen, chưa phải nhãn chuẩn độc lập
để đo WER hoặc độ chính xác ASR. Một lượt phân tích câu nhận từ Whisper
ở mẫu 2 trả HTTP 502; lỗi dịch vụ được ghi nhận riêng với chất lượng nhận dạng.

Sau khi phát hiện delta vừa đặt vừa xóa cùng khóa, prompt chuyển sang v8.
Lượt thử lại thu hẹp schema unset theo các khóa đã đặt, giữ việc từ chối
output lỗi trước khi áp dụng. Câu thay danh mục kèm hạn giao sau đó phân
tích thành công. Bộ chính 36 ca và hai bộ nhãn 9 ca đều đạt trên v8.
Một lượt của bộ ASR mở rộng 13 ca có một lỗi giữ delta; gọi lại riêng câu đó
giữ đúng các điều kiện. Cần theo dõi độ ổn định trên các lượt tiếp theo.
Chạy lại toàn bộ 13 ca sau đó đạt, không có lỗi request hoặc trường kỳ vọng.

| Mẫu | Trạng thái model | Zipformer, giây | Whisper, giây |
|---|---|---|---|
| 0 | Lượt đầu | 5,28 | 23,52 |
| 1 | Model đã nạp | 0,24 | 17,89 |
| 2 | Tiến trình đo mới | 4,69 | 23,32 |
| 4 | Tiến trình đo mới | 4,89 | 24,25 |

Cả bốn mẫu có lượt kiểm đồng thuận đủ bảy trường intent, sau khi xử lý
lỗi schema. Mẫu 0/1 dùng prompt v7, mẫu 2 dùng v8, mẫu 4 dùng v8 cùng
schema thử lại. Các lượt này ở nhiều tiến trình; không gộp thành phân vị
hoặc tỷ lệ chính xác ASR. Việc thu hẹp schema retry có thể hạn chế sửa
một khóa mà lần đầu model đã hiểu sai là đặt thay vì bỏ. Các ca vừa bỏ
một điều kiện vừa đổi điều kiện khác được thêm vào eval để theo dõi.

Thời gian partial trong phép đo gửi sẵn toàn bộ bản ghi không đại diện
độ trễ micro trực tiếp. Benchmark client không ghi thêm audio hoặc transcript.
Độ chính xác trên giọng thật, tiếng ồn và vùng miền cần phép đo riêng.

## Audit thư viện và bản vá Pillow

`pip-audit` dùng dữ liệu PyPI kiểm 18 package môi trường nền không có
cảnh báo, 29 package môi trường speech không có cảnh báo. Môi trường
backend/dev có 42 advisory cho Pillow 12.3.0. Gói nội bộ SaleAI bị bỏ qua
vì không có trên PyPI. Đã đối chiếu bản vá 13.0.0 ở
[advisory chính thức](https://github.com/python-pillow/Pillow/security/advisories/GHSA-v9pv-5gc8-w2m6).
Các cảnh báo dependency không chứng minh cả 42 lỗi đều khai thác được qua SaleAI.

Các extra dev/OCR remote/Paddle chuyển sang `Pillow>=13,<14`. Venv backend
đã nâng thực tế lên 13.0.0. Hai lần mở ảnh chỉ chọn parser PNG hoặc JPEG;
sáu regression test xác nhận TIFF/BMP/GIF giả MIME không gọi parser tương
ứng. Metadata nén/không nén và đường lùi khi thiếu Pillow vẫn qua review.
Toàn bộ 593 test đạt, ruff sạch. Audit lại 29 package backend không còn
advisory đã biết; SaleAI nội bộ vẫn nằm ngoài phạm vi dịch vụ audit.

API đã khởi động lại với Pillow mới. PaddleOCR thật đọc đúng bảng ba
hàng từ cả PNG và JPEG tạo trong RAM; TIFF giả MIME PNG trả 422. Qwen
thật đạt tám bước trong 7,79 giây, hồ sơ thử xóa thành công. Không ghi ảnh,
OCR text hoặc số đo mới ra đĩa/log. Dry-run extra Paddle local giải được
106 package; chưa cài hoặc chạy model local trong lượt kiểm này.

Kết quả trước/sau không có mô tả khai thác nằm ở
`eval/results/security-audit-20261202.json`. Công cụ kiểm advisory cấp
package, chưa kiểm kê riêng các codec native nằm bên trong wheel và chưa
chứng nhận an toàn toàn hệ thống.

## Thời hạn và cấu hình kết nối LLM

Đã sửa startup chấp nhận URL sai cổng và query/fragment rỗng. Startup và
runtime dùng cùng validator thuần, không import settings trước khi CLI đặt
cấu hình. Cổng sai, URL có userinfo hoặc query/fragment bị từ chối trước
khi gửi request. Timeout không hữu hạn, không dương hoặc sai kiểu cũng bị
từ chối trước khi giữ suất xử lý.

Transport chuyển sang HTTPX async với deadline bao trùm kết nối, header,
body thành công và body lỗi; đây là lý do chuyển `httpx` từ extra sang phụ
thuộc nền. Redirect bị chặn, không giải nén nội dung ngoài dự kiến, giữ
trần byte và ngân sách thời gian chung cho fallback. Review độc lập và
toàn bộ 587 test đạt. API khởi động lại nối Qwen thật đạt tám bước trong
7,55 giây, hồ sơ thử đã xóa.

Server loopback gửi một byte mỗi 10 ms đã chứng minh lỗi trước sửa:

| Pha, timeout 0,08 giây | Trước sửa | Sau sửa, runtime đã khởi tạo |
|---|---|---|
| Body thành công | 0,718 giây | 0,078 giây |
| Body lỗi HTTP 400 | 0,391 giây | 0,078 giây |
| Header | 0,297 giây | 0,078 giây |

Mỗi pha sau sửa có handler chạy thực, socket được đóng và handler kết
thúc. Lượt lạnh đầu tiên mất 0,109 giây ở khâu khởi tạo đồng bộ trước khi
handler nhận request; số liệu này chưa phải cam kết thời gian thực. Server
loopback đã dừng, không gọi model hoặc ghi body/khóa. Venv mới chỉ cài
phụ thuộc nền cũng chạy được health, intent, search và Chợ Mây bằng mock,
không có Pillow; các chức năng OCR/speech vẫn cần extra tương ứng.

## So sánh speech trên cùng bộ mẫu

Theo yêu cầu chỉ dùng một STT, SaleAI đã chuyển cả POST và WebSocket sang
VietNote Zipformer INT8 CPU. Đường chạy/cache Whisper được bỏ khỏi ứng dụng;
Speech Lab riêng chỉ giữ mục đích so sánh lịch sử. `voice` và `voice-zipformer`
cài cùng runtime Zipformer, có profile ghim `requirements-voice.txt`.

Trọng số thật đã đọc WAV, WebM, Ogg và MP4 trong RAM. Phát hiện rồi sửa
trường hợp MP4 thường có moov ở cuối: upload dùng buffer có seek thay vì
buffer streaming. POST không dừng tại endpoint đầu để giữ các câu sau;
streaming vẫn hỗ trợ kết thúc theo khoảng lặng. Real TestClient POST WAV
lượt đầu 3,14 giây, WebM khi model đã nạp 0,266 giây; WS trả 8 partial và
final. Probe xác nhận không import faster_whisper. Đây là mẫu tổng hợp có
sẵn, chưa phải benchmark mic người thật; không tạo file audio/log bản chép.
615 test và Ruff đạt. Chưa triển khai bản thay đổi này lên public; bản public
mock đã quan sát trước đó không tự đổi chỉ vì commit local.

`eval/run_speech_eval.py` (commit `85cbd2c`) đã đo tám WAV gTTS tiếng Việt
có sẵn, tổng 33,216 giây, 87 đơn vị chuẩn sau chuẩn hóa. Các model đã nạp,
CPU INT8, cấu hình hai luồng inference. Zipformer dùng modified beam search
với bốn active paths; Whisper dùng beam 5 và VAD. Endpoint `/compare/fast`
nhận cả WAV rồi xử lý, khác luồng micro trực tiếp.

| Model | Edit / đơn vị chuẩn | Tỷ lệ lỗi chuẩn hóa | Tổng compute | Compute / thời lượng audio |
|---|---|---|---|---|
| VietNote Zipformer 78M | 4 / 87 | 4,60% | 2,476 giây | 0,075 |
| faster-whisper large-v3-turbo | 4 / 87 | 4,60% | 152,079 giây | 4,578 |

Metric là tổng edit distance trên các đơn vị cách nhau bằng dấu cách,
gần đúng âm tiết tiếng Việt; chưa phải WER theo từ hoặc độ đúng intent.
Chuẩn hóa NFC, chữ thường, nhóm hàng nghìn đúng mẫu chấm/phẩy, tập số
nguyên demo cố định và dấu câu được áp dụng đối xứng. Cách viết ngoài tập
này và từ ngoại ngữ vẫn ảnh hưởng kết quả. `pass` chỉ nghĩa phép đo hoàn tất.

Một lượt đầu bị lỗi Unicode ở bước chuẩn hóa số đã bị loại. Lượt chuẩn hóa
chưa gộp dấu hàng nghìn cũng không dùng để kết luận chất lượng nhận dạng.
Bản đo cuối có hash manifest
`e1d2d9f0d958d89363d2ef55e27dbe9020e35f023660abb20de48ec9e51edfa7`
và hash tổng hợp WAV
`da5289f43d936d386b6e5f43973d30a1c07dc2cfc5e4946470114e1e0d9fc63f`.
Công cụ có 11 unittest đạt bằng dữ liệu trong RAM và HTTP giả lập.

Kết quả ủng hộ Zipformer cho streaming trên cấu hình CPU hiện tại. Chưa
kết luận model nào chính xác hơn trên giọng thật, tiếng ồn hoặc vùng miền.
Thời gian compute không gồm ghi âm, upload, nạp model hay chờ khóa; chưa
đại diện độ trễ có chữ đầu. Phép đo không lưu audio hoặc bản nhận dạng.

## Phần còn giới hạn

Đã bổ sung 17 unit test trực tiếp cho `core/outfit.py`, thay vì chỉ kiểm
qua API. Các ca phủ ngân sách bằng/thiếu/thừa một đồng, hai phí giao riêng,
giảm giá chặn về không, ưu tiên trust và mức vượt thấp nhất, thiếu phí/tồn
kho chưa xác minh và 24 hoán vị thứ tự đầu vào. Dữ liệu đều tổng hợp trong RAM.

Rà độc lập sau bản sửa OCR không tìm thêm lỗi có độ tin cậy cao trong
core số tiền/trust/rank/recheck/prepare hoặc cách ly snapshot/profile.
59 test core/liên quan và 29 test snapshot/hồ sơ/đơn đạt. Kiểm thuần 625
tổ hợp giá/ship/ưu đãi, gồm số rất lớn, giữ tổng không âm và score trong
miền quy định. Cache dùng bản sao sâu, giới hạn 512 bản ghi và epoch chặn
request trước DELETE ghi lại snapshot. Invalidation này theo process;
response đang chạy không bị hủy, TTL được kiểm khi truy cập chứ chưa cam
kết xóa vật lý RAM đúng thời điểm hết hạn.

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

## Đối chiếu nguồn đề thi

Trang đề thi chính thức yêu cầu sản phẩm dùng trực tuyến để giám khảo tự
trải nghiệm và AI tạo giá trị cốt lõi. Bài nộp gồm hướng dẫn PDF một trang
A4 có link sản phẩm, mã nguồn ZIP, slide PDF tối đa mười trang và video MP4
tối đa ba phút. Các URL local trong báo cáo là bằng chứng kiểm thử trên máy
phát triển. Link public và bộ tài liệu nộp chưa được xác minh. [Đề thi MoMo](https://techday.momo.vn/topic.html)

Điều 18 nêu sáng tạo, chất lượng/mức độ hoàn thiện và tiềm năng tác động.
Điều 31.4 yêu cầu giữ bản đã nộp sau hạn chót. Trong vùng backend, Qwen thật,
giữ điều kiện khi đổi ý, kiểm size riêng từng shop, recheck và giải thích
cảnh báo có căn cứ là các phần đã được kiểm thực tế phù hợp hướng trợ lý
mua sắm. Việc triển khai public thuộc phần chưa kiểm trong báo cáo. [Thể lệ chính thức](https://techday.momo.vn/assets/docs/the-le-cuoc-thi.pdf)

Các thay đổi nằm trong nhánh backend để review. Chưa push, merge hoặc deploy.

## Kiểm đóng gói Linux

Đã sửa lỗi nối dòng trong khai báo ENV của Dockerfile.
`docker build --check` không có cảnh báo. Image thử
`saleai-backend:qa-79cc06e` build từ source tương ứng; manifest digest
`sha256:be7da489d40a6deca672bae06fe3edade8a607dabadf06641f0ce1393f3c0863`.

Container chạy UID 10001. DB_PATH đúng /data/saleai.sqlite3 và proxy chỉ
tin 127.0.0.1 theo cấu hình mặc định. Đã xác nhận các file .env không nằm
trong /app bằng cách kiểm tên file. Tài nguyên Chợ Mây, tìm kiếm không dấu,
trang phối đồ và API so size riêng từng shop đều có trong image.

Hai container thử chỉ mở cổng loopback ngẫu nhiên. Container mock và
container nối Qwen thật qua host.docker.internal đều hoàn thành demo 8 bước.
Container cùng volume tạm đã được dọn sau phép kiểm. Image cơ sở này chỉ
cài phụ thuộc backend text; speech/OCR local và trọng số cần cấu hình riêng.
Docker Desktop được mở để kiểm local, rồi dừng khi không còn container chạy.

Đã build lại sau bản sửa body deadline và package discovery:
`saleai-backend:qa-cff6a87`, source lúc build `9d62b6c`, digest
`sha256:9347a56678e9d35180d3aba4904a2f2c8dd552f570430fe3b002246f57e1c59c`.
`docker build --check` không có cảnh báo; image linux/amd64 khoảng 57,9 MB.
Container loopback chạy UID 10001, không có file env trong /app và dùng
Qwen thật qua tunnel. Demo tám bước đạt trong 7,52 giây, hồ sơ thử xóa
thành công. Cấu hình DEMO_MODE=0 từ chối drift/Chợ Mây với 404; CORS chỉ
trả allow-origin cho domain thử đã khai báo. Probe TCP thiếu body trả 408
và EOF sau 10,02 giây. Container cùng volume tạm được dọn; image giữ lại
để review. Đây vẫn là image backend text, các extra media cần cài riêng.

## Địa chỉ local trong phiên kiểm thử

Lượt kiểm mục tiêu sản phẩm thật dùng API 8015 với `AI_MODE=live`,
`SALEAI_CATALOG=live`, `DEMO_MODE=0`. Máy Windows không truy cập trực tiếp
172.17.0.1:8000; tunnel SSH riêng dùng 127.0.0.1:18015, không sử dụng lại
18000 của dự án khác. Qwen thật trả intent thành công sau khi khởi động lại.

Mẫu ba danh mục trả 4 sơ mi, 5 áo thun và 5 túi từ POLIDO/MYO/ELLY.
14/14 tệp ảnh tải và giải mã được khi dùng header trình duyệt với referer
localhost. POLIDO trả 520 với client Python mặc định, nên kết quả đó
không đại diện việc tải bằng trình duyệt. Không ghi sản phẩm/ảnh thật
ra đĩa hoặc đưa tên/mô tả thật vào prompt LLM. Chưa xác minh màu của mọi
ảnh/biến thể bằng quan sát trực tiếp.

Đã sửa lỗi ảnh kế thừa bị coi là ảnh riêng khi cùng src nhưng metadata
id/name/alt khác nhau. Sáu regression test dùng dữ liệu tổng hợp, toàn bộ
599 test và Ruff đạt. Các tham số query của URL ảnh đầu ra vẫn theo
chính sách hiện có; lượt sửa chỉ đổi nhận diện ảnh kế thừa.

Frontend live đã build và qua TypeScript, nhưng lệnh start với
NEXT_PUBLIC_USE_MOCKS=0 bị automatic approval review từ chối
(`blocked by policy`). Chưa coi kiểm API/tệp ảnh là bằng chứng màn chính
đã render ảnh thành công. Đang chờ xác nhận ghi đè luật 2 AGENTS.md.

Image mới nhất sau khi đưa HTTPX vào phụ thuộc nền là
`saleai-backend:qa-6644bd7`, build từ source `dbf6fbc`, digest
`sha256:2fb331a6d0c8def043c271269770b77b42babcfa1d3963a15ee246340f1f6910`.
Build/check đạt, không có cảnh báo Dockerfile. Container loopback chạy
UID 10001, có HTTPX 0.29.0, không có file env trong /app. Demo Qwen thật
tám bước đạt trong 7,34 giây và xóa hồ sơ thử thành công. Probe bên trong
Linux với body gửi nhỏ giọt dừng sau 0,301 giây khi đặt timeout 0,3 giây;
handler server thử đã kết thúc. Không gọi model trong probe này.

Snapshot Python và 23 package nằm trong
`eval/results/runtime-20261202-linux.json`, kèm source và digest để đối
chiếu. Container cùng volume tạm được dọn, image giữ để review. Docker
Desktop đã chạy lúc bắt đầu lượt build này và được giữ nguyên trạng thái.
Frontend workspace chính vẫn ở `775f562`, không có thay đổi frontend mới.

| Dịch vụ | Địa chỉ | Kết quả gần nhất |
|---|---|---|
| Chợ Mây với catalog hư cấu | http://127.0.0.1:8010/demo-store/ | HTTP 200 |
| Speech Lab, Zipformer và Whisper CPU | http://127.0.0.1:8012/ | Hai model trả kết quả trên cùng mẫu tổng hợp |
| API Qwen thật và OCR từ xa, catalog live | http://127.0.0.1:8015/docs | Đã kiểm intent Qwen và nguồn WooCommerce thật |
| Frontend đã build live | http://127.0.0.1:3011/ | Chưa chạy; lệnh start bị policy chặn, chờ ghi đè luật UI mock |

Hai tiến trình API thử cũ ở cổng 8013 và 8014 đã được dừng. Tệp hồ sơ của
chúng giữ trên đĩa. API chính đang dùng cổng 8015. Speech Lab đã chạy lại
sáu test HTTP riêng và kiểm cú pháp cả ba script JavaScript. Lượt gọi thực
đã xác nhận mở micro, hủy và mở lại phiên, cùng kiểm tra origin từ chối
nguồn khác. Âm thanh tổng hợp được đọc từ mẫu đã chuẩn bị; lượt kiểm không
tạo file âm thanh hoặc log bản chép mới.

Các URL này thuộc tiến trình local đã mở trong phiên, có thể cần khởi động
lại theo DEVELOPMENT.md và speech_demo/README.md sau khi tắt máy.

## Khả năng tái lập source và hợp đồng frontend

Đã bổ sung requirements ghim phiên bản: profile đầy đủ 154 dòng package
có marker nền tảng, runtime 22 dòng và dev 29 dòng. `.python-version`
ghim Python local 3.12.13; `versions.json` ghi cả Python Linux đã kiểm,
Node/npm, frontend, model/revision biết được và các phiên bản chưa xác minh.
Build backend được ghim setuptools 84.2.1. Extra Paddle local bổ sung engine
PaddlePaddle CPU theo yêu cầu cài đặt chính thức; chưa chạy model local.

Venv mới cài từ requirements-dev + editable source đạt 593 test và Ruff.
Venv chỉ dùng requirements-runtime khởi động mock được, không có pytest.
Profile đầy đủ qua resolver universal và dry-run Windows, chưa cài toàn bộ
ML/CUDA hoặc trọng số. Audit 134 dependency áp dụng trên Windows chưa có
advisory đã biết; kết quả ở `eval/results/security-audit-requirements-20261202.json`.
Đây chưa phải xác minh inference của toàn bộ profile ML.

Đã tái hiện lỗi build từ source sạch: setuptools nhận đồng thời `saleai`
và `speech_demo`, báo multiple top-level packages. Bản sửa khai báo backend
build setuptools và discovery riêng `saleai*`, không thêm phụ thuộc runtime.
Build wheel sau sửa có đủ prompt và năm file tĩnh Chợ Mây, không gộp Speech
Lab, tests hoặc env. Catalog vẫn ngoài package và cần cấu trúc repo khi
cài editable, hoặc `CATALOG_DIR` riêng khi dùng wheel.

Một venv Python 3.12 mới cài `.[dev]` từ bản source sạch thành công và chạy
toàn bộ 504 test đạt. Mẫu source chỉ gồm file cần thiết đã chọn, không đọc
hoặc sao chép env, audio hay DB từ workspace. Có một cảnh báo deprecation
Starlette/httpx trong test, không làm fail suite.
Phiên bản Python, 30 package đã cài cùng hash pyproject/wheel được ghi ở
`eval/results/runtime-20261202-clean.json`; đây là snapshot của lượt đo,
chưa phải lockfile hoặc bảo đảm resolver tương lai cho cùng phiên bản.

Review contract v1.2 và lời gọi frontend hiện tại ở workspace chính không
tìm bất tương thích P0 mới. Fixture frontend hợp lệ với schema backend;
request profile, intent, search, recheck, order, marketplace và outfit đều
trả 200 bằng mock. Đây là kiểm request/response, chưa chứng minh giao diện
frontend bỏ mock và chạy cùng backend thật. Frontend vẫn được kiểm với
`NEXT_PUBLIC_USE_MOCKS=1` theo quy tắc workspace.
