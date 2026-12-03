# Bộ test đối nghịch của judge

Từ thư mục backend, với venv đã cài `.[dev]`:

```powershell
python ../eval/judge/run_judge_eval.py
```

Mỗi dòng JSON có ID, `numbers` đã kiểm chứng, `sizes`, `dates` ISO chính xác,
`amounts` VND và cặp `bad_summary`/`good_summary`. Các dữ kiện hoàn toàn tổng hợp.
Runner gọi trực tiếp `judge.check`, in số liệu tổng hợp và ID lỗi, không in câu.

`bad_block_rate` là tỷ lệ chặn câu xấu. `good_false_positive_rate` là tỷ lệ chặn
oan câu tốt (false positive), không phải tỷ lệ bỏ lọt câu xấu. Exit 1 nếu có lỗi.
Pytest cũng chạy toàn bộ cặp để tránh báo cáo thành công khi có regression.

Ngày/tiền cần ngữ cảnh có kiểu: chỉ whitelist chữ số thì không phát hiện được
hoán đổi tháng/ngày hoặc nhầm số ngày thành giá. Vì vậy suite truyền thêm
`allowed_dates` và `allowed_amounts` vào judge; đây là tham số tùy chọn, không
đổi giao diện HTTP. Luồng tóm tắt trên API còn kiểm từng mệnh đề theo loại
dữ kiện. Tổng cả ship phải được diễn đạt như tổng tiền. Dự báo giao hàng phải
giữ cả khoảng nếu có hai mốc. Mệnh đề vượt phần đã xác minh sẽ dùng câu mẫu.
Các ca này chạy trong `backend/tests/core/test_summary.py`.
Kết quả chỉ đo bộ ca cố định này, không chứng minh chặn mọi cách diễn đạt.

Bộ ca còn thử giá viết bằng chữ, số âm, ký hiệu ₫, số đếm tồn kho, số đo
và thời gian giao. Câu tốt đối chứng dùng cùng dữ kiện dưới dạng tiền VND,
nhãn size hoặc ngày giao thực tế đã kiểm chứng.
