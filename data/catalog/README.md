# Catalog hư cấu cho demo

Mọi shop và sản phẩm ở đây là **HƯ CẤU**, chỉ để chạy thử bộ kiểm chứng. Không chép dữ liệu sàn thật.

Codex tạo `shops.json` và `products.json` theo `docs/tasks/codex-backend.md`. `MockMarketplaceAdapter` đọc hai file này, mỗi biến thể màu thành một `Offer` (xem `docs/api-contract.md`).

- Ngày giao lưu dạng **tương đối**: `eta_days: [min, max]` tính từ "hôm nay" (`SALEAI_TODAY`), để demo chạy được mọi ngày.
- Link luôn là `https://example.com/saleai-demo/<product_id>`.
- Phải giữ đủ các ca demo trong `docs/product.md`.
