# Kết nối LLM từ EC2

`GET /health` chỉ xác nhận ứng dụng hoạt động; không xác nhận suy luận LLM.
Workflow `Diagnose and repair LLM connection` kiểm tra cả danh sách model và
một câu trả lời tổng hợp cố định, chỉ in trạng thái và thời gian xử lý.
Nội dung câu trả lời, transcript và khóa riêng không được ghi log.

Nếu EC2 truy cập được Tailscale của máy LLM, giữ
`LLM_BASE_URL=http://100.79.95.2:8000/v1`. Khi EC2 chưa có đường kết nối này,
có thể dùng relay SSH giới hạn cho đúng API LLM:

1. Chạy `prepare-tunnel`. EC2 tự tạo khóa Ed25519 riêng trong
   `/etc/saleai/llm-tunnel`, quyền thư mục 0700, khóa 0600. Chỉ khóa công khai
   có tiền tố `SALEAI_LLM_PUBLIC_KEY=` xuất hiện trong kết quả workflow.
2. Thêm khóa công khai vào `authorized_keys` của tài khoản máy LLM với
   tùy chọn `restrict,command="/usr/bin/nc -N -n -w 40 100.79.95.2 8000"`.
   Máy LLM cần OpenBSD netcat hỗ trợ `-N`. Khóa này không cho mở shell,
   PTY, agent forwarding hay chuyển tiếp cổng SSH tùy ý.
3. Đặt Variable `LLM_SSH_HOST_KEY` bằng đúng dòng khóa máy chủ SSH đã xác minh
   cho `[103.9.79.180]:2227`, rồi chạy `start-tunnel`.
4. Chỉ khi kiểm tra suy luận qua relay đạt mới đổi Variable
   `LLM_BASE_URL=http://127.0.0.1:18080/v1` và chạy deploy để app nạp cấu hình.

Relay dùng Python chuẩn và OpenSSH sẵn trên Ubuntu, không thêm thư viện Python.
Service `saleai-llm-tunnel.service` chỉ nghe `127.0.0.1:18080`. Mỗi kết nối
dùng SSH stdio tới lệnh cố định phía máy LLM, giới hạn bốn kết nối, 45 giây
và 2 MiB. SSH kiểm tra khóa máy chủ được ghim, không dùng agent hoặc hỏi mật khẩu.
Khóa riêng của máy phát triển không được sao chép sang server.

Workflow chạy thủ công với `operation`, hoặc khi helper/workflow được cập nhật
trên nhánh backend. Trong trường hợp push, Variable `LLM_OPS_ACTION` chọn
`diagnose`, `prepare-tunnel` hoặc `start-tunnel`; mặc định là `diagnose`.
Trả Variable này về `diagnose` sau khi sửa kết nối.

Script từ chối ghi đè service không do SaleAI quản lý hoặc chiếm cổng đang
thuộc process khác. Muốn ngừng dùng relay, xác minh kết nối thay thế trước,
đổi URL và deploy, sau đó dừng/disable service và thu hồi đúng khóa công khai
đã cấp trên máy LLM.
