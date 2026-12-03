# GitHub Actions và cấu hình triển khai

Workflow `deploy.yml` chạy kiểm tra backend/frontend trên pull request vào
`main`, khi push `main` hoặc chạy thủ công. Chỉ nhánh `main` có bước deploy.
Máy EC2 nhận đúng `GITHUB_SHA` đã được kiểm tra, kể cả khi chạy lại một lượt cũ.

## Cấu hình trong GitHub

Vào **Settings → Secrets and variables → Actions**. Các cấu hình ứng dụng
được lấy theo thứ tự **Variables → Secrets → mặc định**. Vì vậy các giá trị
đã thêm trong Secrets vẫn dùng được sau khi workflow mới lên `main`.
Nếu cùng một khóa có ở hai tab, giá trị trong Variables được ưu tiên.

Giữ `EC2_HOST`, `EC2_SSH_KEY`, `EC2_USER`, `LLM_API_KEY` trong Secrets.
`EC2_SSH_PORT` nhận từ Variables hoặc Secrets, mặc định 22. Khóa SSH có thể
nhiều dòng; các cấu hình runtime phải là một dòng. Không ghi giá trị bí mật
vào source hoặc log.

Hai khóa **AI_MODE** và **SALEAI_CATALOG** bắt buộc được đặt rõ `mock` hoặc
`live`; workflow không tự chọn mock khi thiếu. Với AI thật cần thêm:

| Khóa | Giá trị cho server hiện tại |
|---|---|
| `AI_MODE` | `live` |
| `SALEAI_CATALOG` | `live` để đọc sản phẩm thật, `mock` để dùng catalog hư cấu |
| `LLM_BASE_URL` | `http://100.79.95.2:8000/v1` |
| `LLM_MODEL_NAME` | `qwen3.5-9b` |
| `LLM_API_KEY` | `EMPTY` nếu server không yêu cầu xác thực |
| `LLM_DISABLE_THINKING` | `1` |
| `LLM_STRUCTURED_MODE` | `off` |
| `NEXT_PUBLIC_USE_MOCKS` | `0` |
| `NEXT_PUBLIC_API_URL` | `https://sale-ai-api.devt.dpdns.org` |
| `CORS_ORIGINS` | `https://sale-ai.devt.dpdns.org` |
| `DEMO_MODE` | `0` |

Server EC2 phải kết nối được địa chỉ Tailscale của LLM. Không dùng cài đặt
STT từ xa với bản backend cũ chưa có adapter. Khi dùng bản có adapter remote,
đặt Variables sau, không cần trọng số STT trên EC2:

```dotenv
BACKEND_EXTRAS=voice-remote,ocr-remote
STT_STREAM_PROVIDER=remote
STT_REMOTE_BASE_URL=https://test-ai-ocr.2bsolu.com
```

Dịch vụ hiện hoạt động không cần key. Nếu bật xác thực `X-API-Key` phía STT,
thêm Secret `STT_API_KEY`. Backend giữ key, frontend không nhận key này.
`ZIPFORMER_MODEL_DIR` chỉ dành cho provider local, không cần ở remote.
Frontend phải dùng client WebSocket để hiện chữ trong lúc nói; UI cũ dùng
POST vẫn nhận transcript sau khi dừng ghi.

Chi tiết giao thức, giới hạn và kiểm chứng: [REMOTE_STT.md](../backend/REMOTE_STT.md).

## Khi workflow đang Queued

`Queued` nghĩa là chưa được chạy; chưa thể quy kết lỗi source hoặc env.
Xem [GitHub Status](https://www.githubstatus.com/) và danh sách job của lượt
chạy. Các nhánh dùng nhóm concurrency riêng; lượt main không bị hủy tự động
giữa lúc deploy. Không đổi runner để xử lý một sự cố của dịch vụ GitHub.

## Áp dụng bản sửa và kiểm tra

Sau khi bản sửa có trên `main`, push mới hoặc **Actions → CI & Deploy to EC2
→ Run workflow → main** để chạy phiên bản workflow mới. Re-run một lượt cũ
vẫn gắn với commit cũ, không áp dụng bản sửa workflow mới.

Deploy tạo env tại `/etc/saleai/backend.env` và `/etc/saleai/frontend.env`,
khởi động lại hai process PM2 `saleai-backend`, `saleai-frontend`. Backend
health phải có `status=ok` và `ai_mode` khớp cấu hình được triển khai; HTTP
200 ở một API còn chạy mock không đủ để đánh dấu live thành công.

Health gate này chưa xác minh inference LLM, model STT, ảnh sản phẩm, bảng
size hoặc tổng tiền từ shop. Kiểm thử các luồng này trên link public là bước
riêng sau deploy; đơn hàng vẫn là mô phỏng theo hợp đồng hiện tại.

## Kết quả kiểm tra bản sửa

Ngày 03/12/2026: actionlint 1.7.12 đạt; 25 test guard của workflow đạt,
backend nhánh sửa 640 test và Ruff đạt. Bản `main` tại `ea1e066` cũng qua
593 test/Ruff và frontend typecheck/build ở chế độ mock trên máy local.
Đây chưa phải kết quả chạy workflow/deploy mới trên GitHub.

`npm audit` của frontend `main` hiện báo Next mức moderate và phụ thuộc
PostCSS mức high; đề xuất tự động liên quan nâng Next major. Bản sửa Actions
không nâng phiên bản frontend. Typecheck/build đạt không thay thế kiểm tra
và xử lý những cảnh báo phụ thuộc này.
