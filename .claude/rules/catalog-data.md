---
paths: ["data/catalog/**"]
---
- Chỉ shop hư cấu, tên có "(HƯ CẤU)", link `https://example.com/saleai-demo/<product_id>`.
- Không chép dữ liệu shop thật (kể cả POLIDO/MYO/ELLY) vào `data/catalog/`; dữ liệu thật chỉ đọc lúc chạy qua `adapters/woocommerce.py` khi `SALEAI_CATALOG=live`.
- `eta_days` tương đối với hôm nay; không ghi ngày tuyệt đối.
- Không xoá/sửa số của các ca demo bắt buộc (`docs/product.md`); thêm mẫu mới thì thêm.
