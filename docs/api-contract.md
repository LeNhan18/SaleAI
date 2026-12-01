# Hợp đồng API SaleAI — v1.2 (01/12/2026)

v1.2: thêm `POST /shop/order/prepare` (chuẩn bị đơn, thanh toán MoMo **mô phỏng**), check `trust` (cảnh báo shop/giá bất thường, chỉ xuất hiện khi có cảnh báo), ghi nhận `POST /shop/marketplaces/prepare` đã có. Không đổi trường nào của v1.1.

v1.1: thêm nguồn thật WooCommerce (POLIDO/MYO/ELLY, `SALEAI_CATALOG=live`), danh mục `tui_xach`, `Offer.color` nullable + `color_unknown`, `Offer.variant_size`/`in_stock`, `SearchResponse.unavailable_shops`, `momo_voucher_vnd`, luật budget/stock cho nguồn thật. Mọi trường mới backend luôn trả về (có mặc định).

Nguồn chuẩn cho `backend/saleai/schemas/shop.py` và `frontend/lib/api.ts`. Agent không sửa file này; cần đổi → ghi vào `docs/tasks/<agent>-questions.md`.

Quy ước: tiền là `int` VND; ngày là chuỗi ISO `YYYY-MM-DD`; thời điểm là ISO 8601 có múi giờ `+07:00`; mọi body JSON; lỗi trả `{"detail": "<câu tiếng Việt an toàn để hiển thị>"}`.

## 1. Kiểu dữ liệu

### DeadlineSpec — hạn nhận hàng do LLM hiểu, **ngày do code tính**
```json
{ "kind": "weekday", "weekday": 0, "inclusive": false, "date": null, "days": null }
```
- `kind`: `"weekday"` | `"date"` | `"days"`.
- `weekday`: 0=Thứ Hai … 6=Chủ nhật (khi `kind=weekday`, lấy lần gần nhất **sau** hôm nay).
- `inclusive`: `false` = "trước thứ Hai" (hạn cuối là ngày hôm trước); `true` = "trong/đến thứ Hai".
- `date`: ISO khi `kind=date`. `days`: số ngày tính từ hôm nay khi `kind=days`.

### ShoppingIntent
```json
{
  "category": "ao_so_mi",
  "occasion": "phong_van",
  "keywords": ["công sở"],
  "color": "trang",
  "budget_max_vnd": 500000,
  "deadline": { "kind": "weekday", "weekday": 0, "inclusive": false, "date": null, "days": null },
  "deliver_by": "2026-12-06",
  "fit": null,
  "material_avoid": [],
  "profile_mode": "self",
  "save_profile": false,
  "inferred_fields": ["category", "color"]
}
```
- `inferred_fields`: trường AI suy ra từ ngữ cảnh mà người dùng không nói thẳng ("áo phỏng vấn" → `ao_so_mi`, màu `trang`). Frontend hiện chip có chữ "(gợi ý)". Người dùng nói rõ giá trị nào thì bỏ trường đó khỏi danh sách.
- `category`: `"ao_so_mi" | "ao_thun" | "quan_tay" | "quan_jean" | "vay" | "tui_xach" | "khac"` hoặc `null`. `tui_xach` chỉ có hàng ở nguồn thật (ELLY).
- `color`: mã màu chuẩn hoá: `"trang" | "den" | "xanh_nhat" | "xanh_navy" | "xam" | "be" | "hong" | "khac"` hoặc `null`.
- `budget_max_vnd`: trần **tổng tiền đến tay** (đã gồm ship).
- `deliver_by`: hạn cuối nhận hàng (ngày cuối còn chấp nhận) — **backend tính** từ `deadline` + hôm nay; LLM không điền.
- `fit`: `"om" | "regular" | "rong" | null` (null → dùng form trong hồ sơ, không có thì `regular`).
- `profile_mode`: `"self"` (hồ sơ lâu dài) | `"temp"` (mua cho người khác, hồ sơ tạm).
- `save_profile`: `true` chỉ khi người dùng nói rõ "lưu…".

### IntentDelta — khi đổi yêu cầu giữa chừng
```json
{ "set": { "color": "xanh_nhat" }, "unset": [] }
```
Chỉ các khoá của `ShoppingIntent` trừ `deliver_by`. Backend áp delta, tính lại `deliver_by`, trả danh sách trường đã đổi.

### Measurements & Profile
```json
{
  "anon_id": "8f6c…",
  "measurements": { "chest_cm": 92, "waist_cm": 78, "shoulder_cm": 44, "height_cm": 172, "weight_kg": 65 },
  "fit_pref": "regular",
  "region": "TP.HCM",
  "default_budget_vnd": 500000,
  "updated_at": "2026-12-04T09:00:00+07:00"
}
```
Mọi trường trong `measurements` có thể `null`.

### SizeChart
```json
{ "measure_type": "garment", "rows": [ { "size": "L", "chest_cm": 98, "shoulder_cm": 44, "length_cm": 72, "waist_cm": null } ] }
```
- `measure_type`: `"garment"` (số đo áo) | `"body"` (số đo cơ thể người mặc).

### Offer — một biến thể cụ thể từ adapter
```json
{
  "offer_id": "gio-oxford-xanhnhat",
  "product_id": "gio-oxford",
  "shop_id": "nha-may-gio",
  "shop_name": "Nhà May Gió (HƯ CẤU)",
  "title": "Sơ mi Oxford tay dài",
  "url": "https://example.com/saleai-demo/gio-oxford",
  "image_url": null,
  "color": "xanh_nhat",
  "color_label": "Xanh nhạt",
  "category": "ao_so_mi",
  "material": "Cotton Oxford",
  "price_vnd": 399000,
  "shipping_fee_vnd": 30000,
  "verified_discount_vnd": 0,
  "momo_voucher_vnd": 0,
  "eta_from": "2026-12-05",
  "eta_to": "2026-12-06",
  "stock_by_size": { "M": 4, "L": 3, "XL": 0 },
  "size_chart": { "measure_type": "garment", "rows": [] },
  "rating": 4.8,
  "review_count": 312,
  "return_days": 7,
  "variant_size": null,
  "in_stock": null,
  "source": "mock_catalog",
  "checked_at": "2026-12-04T20:47:00+07:00"
}
```
`stock_by_size`, `size_chart`, `eta_from/eta_to`, `shipping_fee_vnd` có thể `null` → kiểm tra tương ứng là `unverified`.
- `source`: `"mock_catalog"` (catalog hư cấu) | `"woocommerce"` (sản phẩm thật của POLIDO/MYO/ELLY). Với `woocommerce`: `url`/`image_url` luôn `https://` đúng domain shop; `shipping_fee_vnd`, `eta_from/eta_to`, `size_chart`, `stock_by_size` là `null`; `verified_discount_vnd`, `momo_voucher_vnd` = 0; `offer_id` dạng `<polido|myo|elly>-<id>[-<variation_id>]`.
- `color`: mã màu như `ShoppingIntent.color` hoặc **`null`** khi nguồn thật không ghi màu (check `color` → `unverified/color_unknown` nếu intent có màu).
- `variant_size`: size của đúng biến thể SKU ở nguồn thật (chỉ là lựa chọn của shop, không phải size gợi ý), `null` ở mock.
- `in_stock`: trạng thái còn hàng của SKU ở nguồn thật; `null` khi không xác định được size cụ thể hoặc ở mock.
`momo_voucher_vnd` (mặc định `0`, điểm nhấn thi đấu — xem `docs/product.md`): số tiền ưu đãi MoMo mock, trừ trực tiếp vào `total_vnd`; không bao giờ âm, không vượt `price_vnd + shipping_fee_vnd`.

### CheckResult
```json
{ "name": "budget", "status": "fail", "reason": "over_budget", "message": "459.000đ + ship 55.000đ = 514.000đ, vượt 500.000đ", "numbers": { "total_vnd": 514000, "budget_max_vnd": 500000 } }
```
- `name`: `"budget" | "size" | "stock" | "delivery" | "color" | "category" | "trust"`.
- `trust` (v1.2, chủ đề Chống lừa đảo): **chỉ thêm vào `checks` khi có cảnh báo**, luôn `status: "unverified"` (không bao giờ `fail`, không loại mẫu). Offer bình thường không có check `trust` → `checks` của ca demo giữ nguyên. Một offer có nhiều dấu hiệu → một check `trust` duy nhất, `reason` là dấu hiệu đầu tiên theo thứ tự dưới, `message` liệt kê tất cả.
- `status`: `"pass" | "fail" | "unverified"`.
- `reason` (mã cố định): `ok`, `over_budget`, `no_budget`, `no_size_chart`, `no_measurements`, `size_not_found`, `out_of_stock`, `stock_unknown`, `late`, `may_be_late`, `eta_unknown`, `no_deadline`, `color_mismatch`, `color_unknown`, `category_mismatch`, và cho `trust`: `price_anomaly`, `low_reviews`, `url_mismatch`.
- `message`: câu tiếng Việt do **template code** sinh (không phải LLM).

### RankedOffer
```json
{
  "offer": { "…": "Offer" },
  "total_vnd": 429000,
  "recommended_size": "L",
  "checks": [ { "…": "CheckResult" } ],
  "all_pass": true,
  "score": 0.86,
  "reasons": ["Đủ mọi điều kiện", "Đánh giá 4,8★ (312)", "Đổi trả 7 ngày"],
  "summary": "Mẫu này 429.000đ cả ship, size L theo bảng size của shop, dự kiến giao Chủ nhật."
}
```
- Kết quả chính chỉ gồm offer **không có check nào `fail`**. Thứ tự: mọi check `pass` trước, có `unverified` sau; trong nhóm xếp theo `score` giảm dần. Tối đa 5. Có ít hơn thì trả đúng số đó.
- `summary`: LLM viết từ dữ kiện đã kiểm chứng, qua judge; trượt thì template.

### RelaxSuggestion
```json
{ "field": "budget_max_vnd", "new_value": 550000, "label": "Nới lên 550.000đ", "extra_results": 2 }
```
`field`: `"budget_max_vnd"` | `"deliver_by"`. Backend tính `extra_results` bằng cách chạy lại bộ lọc.

## 2. Endpoint

### `WS /shop/transcribe/stream` (tùy chọn, điểm nhấn kỹ thuật — xem `docs/ARCHITECTURE.md` mục 9.2; **thêm**, không thay thế `POST /shop/transcribe`)
Client gửi từng chunk audio nhị phân (webm/ogg, ~800–1200ms/chunk) ngay khi `MediaRecorder` phát ra, không chờ dừng ghi. Server trả JSON text frame cho mỗi tin:
```json
{ "type": "partial", "text": "Tìm áo phỏng vấn" }
{ "type": "final", "text": "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.", "duration_ms": 3400 }
{ "type": "error", "detail": "<câu tiếng Việt an toàn để hiển thị>" }
```
- `partial`: đoạn vừa nhận diện xong (ranh giới do khoảng lặng ngắn ~300–500ms), có thể còn đổi ở đoạn kế tiếp — chỉ để hiển thị tạm, không dùng để gọi `/shop/intent`.
- `final`: hết câu (khoảng lặng dài hơn ~800–1000ms) hoặc client gửi `{"type":"stop"}` để chủ động kết thúc. Sau `final`, server đóng kết nối.
- Giới hạn như `POST /shop/transcribe`: ≤60 giây, ≤10MB tổng theo phiên; không ghi audio ra đĩa; không log transcript.
- `AI_MODE=mock`: đóng kết nối ngay với `error` "Chế độ thử không nhận giọng nói, hãy gõ yêu cầu." (giống hành vi 422 của bản multipart) trừ khi `DEMO_MODE=1` thì trả `final` bằng transcript mẫu sau một khoảng trễ giả lập ngắn.

### `GET /health` → `{"status": "ok", "ai_mode": "mock"}`

### `POST /shop/transcribe` (multipart `audio`: webm/ogg/wav/m4a ≤ 60 giây, ≤ 10MB)
→ `{ "transcript": "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.", "duration_ms": 3400 }`
Mock: trả 422 `"Chế độ thử không nhận giọng nói, hãy gõ yêu cầu."` hoặc transcript mẫu nếu `DEMO_MODE=1`.

### `POST /shop/intent`
Request:
```json
{ "text": "Đổi sang xanh nhạt, giữ mọi thứ khác", "current": { "…": "ShoppingIntent | null" }, "anon_id": "8f6c…" }
```
Response:
```json
{ "intent": { "…": "ShoppingIntent (đã áp delta, đã tính deliver_by)" }, "mode": "delta", "changed_fields": ["color"], "needs_clarification": [] }
```
- `mode`: `"new"` khi `current` null hoặc câu là yêu cầu mới; `"delta"` khi sửa.
- `needs_clarification`: danh sách trường bắt buộc còn thiếu (`"category"`) — frontend hỏi lại, không tự đoán.
- Nếu `budget_max_vnd` của intent kết quả là null và hồ sơ (`profile_mode=self`) có `default_budget_vnd` thì backend điền vào `budget_max_vnd` và ghi `"budget_max_vnd"` vào `changed_fields`.

### `POST /shop/search`
Request:
```json
{ "intent": { "…": "ShoppingIntent" }, "anon_id": "8f6c…", "temp_profile": null }
```
- `profile_mode=self` → backend lấy hồ sơ theo `anon_id`; `temp` → dùng `temp_profile` (không lưu).
Response:
```json
{
  "intent": { "…": "ShoppingIntent" },
  "results": [ { "…": "RankedOffer" } ],
  "rejected": [ { "…": "RankedOffer (có ít nhất một check fail)" } ],
  "relax_suggestions": [ { "…": "RelaxSuggestion" } ],
  "profile_used": "self",
  "checked_at": "2026-12-04T20:46:10+07:00"
}
```
- `rejected`: tối đa 5 offer cùng danh mục/màu bị loại, ưu tiên offer bị loại vì đúng **một** điều kiện (để demo "vì sao bị loại").
- `relax_suggestions`: chỉ có khi `results` < 3.
- `unavailable_shops`: tên shop thật không đọc được ở lượt này (lỗi mạng/quá thời gian), luôn có, mặc định `[]`; frontend báo "Chưa đọc được dữ liệu từ …". Ở mock luôn `[]`.

### `POST /shop/offers/{offer_id}/recheck`
Request: `{ "intent": { "…" }, "anon_id": "8f6c…", "temp_profile": null, "size": "L" }`
Response:
```json
{
  "status": "unchanged",
  "changes": [ { "field": "price_vnd", "before": 399000, "after": 419000 } ],
  "result": { "…": "RankedOffer | null" },
  "open_url": "https://example.com/saleai-demo/gio-oxford",
  "checked_at": "2026-12-04T20:47:05+07:00"
}
```
- `status`: `"unchanged"` | `"changed"` (còn đạt) | `"no_longer_fits"` (thay đổi làm một check fail) | `"unavailable"` (adapter lỗi/quá thời gian → `result` là dữ liệu lần trước, các check liên quan `unverified`).
- Thời gian chờ adapter tối đa 3 giây.

### `POST /shop/order/prepare` (v1.2) — chuẩn bị đơn, **không có thanh toán thật**
Request: `{ "intent": ShoppingIntent, "anon_id": "…", "temp_profile": null, "offer_id": "gio-oxford-xanhnhat", "size": "L" }`
Backend chạy lại đúng luồng recheck rồi trả phiếu đơn; mọi con số từ `core/`, không từ LLM.
```json
{
  "simulated": true,
  "recheck_status": "unchanged",
  "order": {
    "offer_id": "gio-oxford-xanhnhat", "title": "Sơ mi Oxford tay dài", "shop_name": "Nhà May Gió (HƯ CẤU)",
    "color_label": "Xanh nhạt", "size": "L",
    "price_vnd": 399000, "shipping_fee_vnd": 30000, "verified_discount_vnd": 0, "momo_voucher_vnd": 20000,
    "total_vnd": 409000, "eta_from": "2026-12-05", "eta_to": "2026-12-06", "return_days": 7,
    "open_url": "https://example.com/saleai-demo/gio-oxford"
  },
  "checks": [ { "…": "CheckResult" } ],
  "can_pay": true,
  "note": "Thanh toán MoMo trong bản demo là mô phỏng, không trừ tiền."
}
```
- `recheck_status`: như `/recheck`. `checks`: kết quả kiểm tra lại.
- `can_pay` = `true` chỉ khi `recheck_status` ≠ `no_longer_fits`/`unavailable`, `total_vnd` khác `null` và không check nào `fail`. Nguồn `woocommerce` luôn `false` (chưa có phí ship) → frontend chỉ cho "Mở trang shop".
- Không nhận và không trả thông tin thẻ/tài khoản/ví. Không có endpoint thanh toán.
- Offer không tồn tại → 404; adapter lỗi nhưng đã có dữ liệu lần trước trong bộ nhớ → `recheck_status: "unavailable"`, `can_pay: false`; adapter lỗi và chưa có dữ liệu lần trước (vd server vừa khởi động lại) → 503 `{"detail": "<câu tiếng Việt an toàn>"}`.
- `note`: câu do code chọn theo lý do (`can_pay`; nguồn woocommerce chưa có phí ship; không còn đạt điều kiện; chưa xác minh phí ship), không do LLM viết.

### `POST /shop/marketplaces/prepare` (đã có, ghi nhận ở v1.2)
Người dùng dán link Shopee/TikTok Shop và tự nhập giá/phí ship; backend chuẩn hoá link theo danh sách host cho phép, tính tổng và trạng thái ngân sách. **Không gọi ra sàn**, tiền không được xác minh từ sàn.
Request: `{ "category", "color", "budget_max_vnd", "candidates": [ { "url", "price_vnd", "shipping_fee_vnd" } ≤5 ] }` → Response: `{ "search_term", "destinations": [ { "marketplace": "shopee"|"tiktok_shop", "url" } ], "candidates": [ { "marketplace", "open_url", "link_kind": "product_page"|"shared_link", "price_vnd", "shipping_fee_vnd", "total_vnd", "budget_status": "pass"|"fail"|"unverified" } ], "recommended_index": int|null }`. Schema chuẩn: `backend/saleai/schemas/marketplaces.py`.

### `GET /shop/profile?anon_id=…` → `Profile` hoặc 404
### `PUT /shop/profile` body `Profile` → `Profile`
### `DELETE /shop/profile?anon_id=…` → `{"deleted": true}`

### `POST /shop/demo/drift` (chỉ khi `DEMO_MODE=1`, ngược lại 404)
`{ "offer_id": "gio-oxford-xanhnhat", "price_vnd": 419000, "stock_by_size": { "L": 0 } }` → `{"ok": true}`. `{"reset": true}` khôi phục catalog gốc.

## 3. Quy tắc tính (backend/saleai/core)
- Trust (v1.2), xét theo thứ tự, chỉ thêm check khi có ít nhất một dấu hiệu: `price_anomaly` khi `price_vnd` < 50% trung vị `price_vnd` của các offer cùng `category` trong **cùng lượt tìm** (cần ≥ 3 offer cùng danh mục, không đủ thì bỏ qua luật này); `low_reviews` khi `rating` khác null và `review_count` < 10; `url_mismatch` khi host của `url` không thuộc domain của shop (mock: `example.com`; woocommerce: host shop hoặc `www.` của nó). Không ảnh hưởng `total_vnd`, không loại mẫu.
- `total_vnd = price_vnd + shipping_fee_vnd − verified_discount_vnd − momo_voucher_vnd` (không âm). Intent không có trần → `unverified/no_budget`. `shipping_fee_vnd` null → `budget` `unverified` (reason hiện là `ok`, message "Chưa xác minh phí giao hàng và tổng tiền"), **trừ** nguồn `woocommerce` có `price_vnd` > trần → `fail/over_budget` ("Riêng giá sản phẩm đã vượt ngân sách, chưa tính phí giao hàng") — đúng vì nguồn thật không có giảm giá/voucher nên tổng chắc chắn ≥ giá.
- Size: `need_chest = chest_cm + ease[fit]` với `ease = {om: 4, regular: 8, rong: 14}` khi `measure_type=garment`; `body` thì so trực tiếp `chest_cm`. Chọn size nhỏ nhất có `row.chest_cm ≥ need_chest`; nếu bảng có `shoulder_cm` và hồ sơ có `shoulder_cm` thì loại size có `row.shoulder_cm < shoulder_cm − 1`. Không bảng size → `unverified/no_size_chart`; không số đo → `unverified/no_measurements`; không size nào đủ → `fail/size_not_found`.
- Stock: theo `recommended_size` của đúng offer (màu đã cố định). `0` → `fail/out_of_stock`; khoá không có hoặc `stock_by_size` null → `unverified/stock_unknown`. Nguồn `woocommerce`: khi `stock_by_size` null nhưng `in_stock` có giá trị và size cần kiểm là `null` hoặc trùng `variant_size` → `in_stock` true = `pass`, false = `fail/out_of_stock`; còn lại `unverified/stock_unknown` (trạng thái chung của sản phẩm nhiều lựa chọn không chứng minh còn một size cụ thể).
- Delivery: `eta_to ≤ deliver_by` → pass; `eta_from > deliver_by` → `fail/late`; còn lại → `unverified/may_be_late`. Thiếu ETA → `unverified/eta_unknown`; intent không hạn → `pass/no_deadline`.
- Score (0–1): 0,35 độ vừa (khoảng cách `row.chest_cm − need_chest`, gần 0–4cm là tốt nhất) + 0,25 đánh giá (rating/5, phạt nếu `review_count` < 20) + 0,20 đổi trả (`return_days`/7, tối đa 1) + 0,20 chất liệu (không thuộc `material_avoid`, cộng điểm nếu khớp `keywords`).
