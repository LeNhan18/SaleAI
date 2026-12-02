# Điểm demo

Ngày 30/11/2026 người dùng cho phép ưu tiên số mock và bổ sung quy tắc điểm.
Điểm không phải xác suất vừa; mọi check vẫn được tính độc lập trước khi lọc.

Giữ trọng số 0,35 độ vừa + 0,25 đánh giá + 0,20 đổi trả + 0,20 chất liệu.
Độ vừa đạt 0,9 khi dư 0–4cm, sau đó giảm 0,05 mỗi cm. Review dưới 20
giảm một nửa thành phần đánh giá. Đổi trả chặn ở 7 ngày.

Chất liệu của catalog hư cấu có bảng hiệu chỉnh `MATERIAL_FIT` trong core/rank.py;
chất liệu khác mặc định 0,5; thiếu chất liệu bằng 0. Từ khoá khớp cộng 0,1
(chặn ở 1), chất liệu cần tránh bằng 0. Đây là hệ số demo hiệu chỉnh từ mock,
không khẳng định chất lượng chất liệu thực tế. Không tra điểm theo offer_id.

Thêm phạt sử dụng ngân sách: `0,5 × max(0, tổng/trần − 0,85)`.
Kết quả chặn [0,1], làm tròn 2 chữ số (chỉ điểm, không làm tròn rủi ro).
Vì vậy tăng riêng tổng Oxford từ 429.000 lên 449.000 giảm điểm 0,02.

Enum hợp đồng chưa có mã thiếu phí ship: dùng status `unverified`, reason `ok`
và message nêu rõ chưa xác minh tổng tiền. `no_budget` chỉ dùng khi chưa có trần.

Mục 9: thành phần phạt giá dùng tổng trước voucher MoMo. Tổng đến tay và
check ngân sách vẫn trừ voucher. Cách này giữ điểm 0,88/0,86 của fixture mới.

Gợi ý nới điều kiện chạy lại bộ lọc và xếp hạng. `extra_results` đếm mẫu mới
trong danh sách tối đa năm kết quả nhìn thấy, dùng mã sản phẩm để tránh đếm
hai biến thể của cùng một sản phẩm WooCommerce.
