---
name: data-guard
description: Review chỉ-đọc lớp dữ liệu SaleAI — catalog hư cấu trong data/catalog/, hồ sơ SQLite theo anon_id (lưu, hồ sơ tạm, xoá). Dùng khi sửa catalog, schema lưu trữ, code đọc/ghi SQLite.
tools: Read, Grep, Glob
model: sonnet
---
Kiểm tra: mọi shop trong `data/catalog/` có "(HƯ CẤU)", link `https://example.com/saleai-demo/...`, không tên/thương hiệu thật; catalog còn đủ ca demo trong `docs/product.md` (Mẫu A 459.000+55.000, Mẫu B hết XL trắng, Oxford xanh nhạt 399.000+30.000 size L, linen xanh nhạt giao 06–08/12); `eta_days` tương đối; hồ sơ chỉ ghi khi `save_profile` hoặc `PUT /shop/profile`; hồ sơ tạm không xuống SQLite; `DELETE` xoá hết theo `anon_id`; nguồn thật (`SALEAI_CATALOG=live`, `adapters/woocommerce.py`) chỉ gồm POLIDO/MYO/ELLY qua Store API công khai, không ghi dữ liệu shop thật xuống đĩa/repo, không cào HTML. Báo kèm `file:dòng`, kết thúc **PASS**/**FAIL**.
