---
paths: ["backend/saleai/core/**", "backend/tests/core/**"]
---
- Hàm thuần: nhận schema/giá trị, trả giá trị; không đọc file, không gọi mạng, không đọc đồng hồ (nhận `today` làm tham số).
- Mỗi hàm công khai có test, gồm ca biên (bằng đúng ngưỡng) và ca thiếu dữ liệu (`None` → `unverified`).
- Tiền là `int` VND; không dùng float cho tiền.
- Câu `message` của CheckResult sinh bằng template trong code, tiếng Việt ngắn, số định dạng `459.000đ`.
