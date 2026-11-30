# Đề bài Codex — backend SaleAI (vòng 1, hạn 01/12 tối)

Nhánh: `feat/backend-codex` · Vùng: `backend/**`, `data/**`, `eval/**` · Đọc trước: `AGENTS.md`, `CLAUDE.md`, `docs/product.md`, `docs/api-contract.md`.

Khung đã có: `saleai/schemas/shop.py` (đủ schema theo hợp đồng), `saleai/config.py` (`today()`), `saleai/ai/llm_client.py` (`chat_json` + JSON schema), `saleai/ai/judge.py`, `run_live.py`, `tests/conftest.py` (mock + ghim 2026-12-04). **Dữ liệu tham chiếu:** `frontend/mocks/*.json` là đầu ra kỳ vọng của ca demo — backend ở `AI_MODE=mock` + `SALEAI_TODAY=2026-12-04` phải ra cùng số, cùng thứ tự, cùng `reason` (câu `message`/`summary` được phép khác chữ).

Làm theo thứ tự, mỗi mục một commit, test xanh trước khi sang mục sau.

## 1. Catalog hư cấu — `data/catalog/shops.json`, `products.json`
- 6 shop "(HƯ CẤU)", ~30 sản phẩm sơ mi/áo thun/quần, mỗi sản phẩm 1–3 màu, mỗi màu có `stock_by_size`.
- Trường sản phẩm: `product_id, shop_id, title, category, material, price_vnd, shipping_fee_vnd, eta_days:[min,max], size_chart, rating, review_count, return_days, variants:[{color, color_label, stock_by_size}]`. Một vài sản phẩm cố ý thiếu `size_chart` hoặc `shipping_fee_vnd` để có ca `unverified`.
- **Bắt buộc giữ đúng số** (lấy từ `frontend/mocks/search_white.json`, `search_lightblue.json`): `gio-oxford` (trắng + xanh nhạt), `pho-congso`, `lam-lua`, `lam-linen`, `aodep-basic` (Mẫu A), `moc-slim` (Mẫu B, XL trắng = 0), `pho-premium`. Với hôm nay 04/12: `eta_days` [1,2] → 05–06/12, [2,4] → 06–08/12.

## 2. Adapter — `saleai/adapters/mock_catalog.py`
- `MockMarketplaceAdapter.list_offers(today) -> list[Offer]` (mỗi biến thể màu = 1 Offer, `offer_id = <product_id>-<color không dấu gạch dưới>` như mock), `get_offer(offer_id, today)`.
- Lớp drift trong bộ nhớ cho `/shop/demo/drift` (ghi đè giá/tồn kho, `reset`).
- Test: đọc catalog, ca thiếu dữ liệu ra `None`, drift + reset.

## 3. Core — `saleai/core/` + `tests/core/` (quy tắc ở `docs/api-contract.md` mục 3)
- `deadline.resolve(spec, today) -> date | None` — "trước thứ Hai" (weekday 0, inclusive false) với 04/12 → 06/12; "đến thứ Hai" → 07/12; `date`, `days`.
- `total.compute(offer) -> int | None` và `check_budget(...)`.
- `size.recommend(chart, measurements, fit) -> (size | None, need_chest, row_chest, CheckResult)`.
- `stock.check(offer, size)`, `delivery.check(offer, deliver_by)`, `match.check_color/check_category`.
- `delta.apply(intent, delta) -> (intent, changed_fields)` — chỉ đổi đúng khoá; bỏ khoá khỏi `inferred_fields` khi người dùng nói rõ.
- `rank.run(offers, intent, profile) -> (results, rejected, relax)` — lọc cứng, thứ tự, ≤5, `rejected` ưu tiên bị loại vì đúng 1 điều kiện, `relax_suggestions` khi < 3 kết quả (thử trần +10%/làm tròn 50.000đ, và `deliver_by` +2 ngày).
- Test bắt buộc: các ca trong `CLAUDE.md` mục Testing + biên (bằng đúng trần, `eta_to == deliver_by`, ngực áo bằng đúng `need_chest`) + null → `unverified`.

## 4. Router + service — `saleai/routers/shop.py`, `profile.py`, `demo.py`; include trong `main.py`
- `POST /shop/search`, `POST /shop/offers/{id}/recheck` (so với lần trước: client gửi lại intent; backend đọc offer mới từ adapter, so `price_vnd`, `shipping_fee_vnd`, `stock_by_size[size]`; timeout 3s → `unavailable`).
- `GET/PUT/DELETE /shop/profile` — SQLite qua SQLModel, file `settings.db_path`, tạo bảng khi khởi động; truy vấn tham số hoá.
- `POST /shop/demo/drift` chỉ khi `DEMO_MODE=1`.
- Test API bằng `TestClient`: ca demo trắng → xanh nhạt khớp mock; recheck unchanged + changed (drift giá 419.000) + no_longer_fits (drift L=0).

## 5. Intent — `saleai/services/intent.py`, `saleai/prompts/intent.md` (v1)
- `AI_MODE=mock`: bảng câu mẫu → intent/delta cố định (2 câu demo + "lần này mua cho em tôi" → `profile_mode=temp` + "lưu số đo này" → `save_profile=true`), câu lạ → `needs_clarification=["category"]`.
- `AI_MODE=live`: `chat_json` với JSON schema `{mode, intent|delta}`; prompt có danh sách mã màu/danh mục, quy tắc "áo phỏng vấn → ao_so_mi + màu trang + ghi inferred_fields", ví dụ few-shot cho delta. Validate pydantic, sai → thử lại 1 lần → 502 an toàn. Backend tính `deliver_by`, điền ngân sách mặc định từ hồ sơ.
- `POST /shop/intent`. Test ở mock.

## 6. Giọng nói — `saleai/ai/stt.py`, `POST /shop/transcribe`
- faster-whisper (extra `voice`), nạp model 1 lần (lazy), `language="vi"`, `vad_filter=True`, đọc audio từ bytes trong bộ nhớ (không ghi file), giới hạn 10MB/60 giây, không log transcript.
- Mock: 422 câu thông báo; `DEMO_MODE=1` → transcript mẫu.

## 7. Tóm tắt — `saleai/services/summary.py`
- Template mặc định; `live` gọi LLM với JSON dữ kiện đã kiểm chứng (`total_vnd`, `recommended_size`, ngày giao, trạng thái), qua `judge.check(text, numbers, sizes)`; trượt → template. Không đưa `title`/mô tả shop vào prompt.

## 8. Eval — `eval/intent/cases.jsonl` (≥30 ca) + `eval/run_intent_eval.py`
Câu mới, delta, đổi ngân sách/ngày, phủ định chất liệu, mua cho người khác, lưu hồ sơ, câu thiếu danh mục. Chấm theo `eval/intent/README.md`.

## Xong khi
`python -m pytest -q && ruff check .` sạch; `uvicorn saleai.main:app` + frontend `NEXT_PUBLIC_USE_MOCKS=0` chạy được ca demo 4 bước ở mock. Câu hỏi → `docs/tasks/codex-questions.md`.
