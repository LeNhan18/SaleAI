---
paths: ["frontend/**"]
---
- Gọi API chỉ qua `lib/api.ts`; kiểu khớp `docs/api-contract.md`.
- Không tự tính tiền/size/ngày; hiển thị `message` và số backend trả.
- `unverified` hiển thị nhãn vàng rõ ràng ("Chưa xác minh", "Có thể giao trễ", "Chưa xác nhận độ vừa"); `fail` chỉ xuất hiện trong mục "Mẫu bị loại".
- Component client có `"use client"`; không `any`; không `dangerouslySetInnerHTML`; localStorage chỉ `anon_id`.
