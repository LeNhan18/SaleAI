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

## 9. (Tùy chọn, điểm nhấn thi đấu — xem `docs/product.md` mục "Điểm nhấn để thắng cuộc thi") `momo_voucher_vnd`
Chỉ làm sau khi mục 1–8 xanh. Hợp đồng đã cập nhật ở `docs/api-contract.md`.
- Thêm field `momo_voucher_vnd: int = 0` vào `Offer` trong `saleai/schemas/shop.py` (và vào catalog mock cho sản phẩm `gio-oxford` ở `data/catalog/products.json`, giá trị `20000`, khớp số frontend đang demo bằng mock trong `frontend/mocks/search_white.json`/`search_lightblue.json`/`recheck_*.json`).
- Sửa `saleai/core/total.py`: `total_vnd = price_vnd + shipping_fee_vnd − verified_discount_vnd − momo_voucher_vnd` (không âm; giữ nguyên hành vi `None` khi `shipping_fee_vnd` null).
- Cập nhật message của check `budget` khi `momo_voucher_vnd > 0` để liệt kê rõ khoản trừ (ví dụ: `"399.000đ + ship 30.000đ − voucher MoMo 20.000đ = 409.000đ, trong ngân sách 500.000đ"`).
- Test: thêm ca `momo_voucher_vnd > 0` vào `backend/tests/core/` (trừ đúng vào total, không âm khi voucher lớn hơn giá), và 1 ca API ở `TestClient` khớp đúng số mock frontend đang dùng cho `gio-oxford` (409.000đ ở cả hai màu, 429.000đ khi drift giá 419.000đ).
- Không bắt buộc cho "Xong khi" — bỏ qua an toàn nếu hết thời gian, không chặn nộp bài.

## 10. (Tùy chọn, rủi ro thấp) Constrained decoding cho LLM
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.1.
- `saleai/ai/llm_client.py`: `chat_json` gửi kèm `extra_body={"guided_json": <schema>}` cho vLLM (OpenAI-compatible, backend `outlines`/`xgrammar`). Bắt lỗi nếu server không hỗ trợ → rơi về đường cũ (gửi thường + retry 1 lần), log 1 dòng cảnh báo, không raise.
- Chỉ ảnh hưởng `AI_MODE=live`. Test: mock HTTP request, assert payload có `guided_json` khi flag bật; assert vẫn hoạt động (rơi về đường cũ) khi server trả lỗi "unknown parameter".

## 11. (Tùy chọn, rủi ro thấp) Bộ test đối nghịch cho judge
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.2.
- `eval/judge/cases.jsonl`: ≥15 case, mỗi case có `numbers` (đã kiểm chứng) + `bad_summary` (câu bịa — sai size/tiền/ngày) + `good_summary` (câu đúng).
- `eval/judge/run_judge_eval.py`: chạy `judge.check` trên cả `bad_summary` và `good_summary` của mỗi case, in tỷ lệ chặn đúng (case xấu bị chặn) và tỷ lệ qua nhầm (case tốt bị chặn oan). Không cần LLM/GPU thật.

## 12. (Tùy chọn, rủi ro trung bình — cần `correctness-reviewer` duyệt) So khớp ngữ nghĩa trong `core/match.py`
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.3. Chỉ làm sau mục 1–8 xanh.
- Thêm so khớp embedding (CPU, lazy-load, ví dụ `sentence-transformers/all-MiniLM-L6-v2`) cho `keywords` khi không khớp chuỗi chính xác với `material`/`title`. Ngưỡng cosine cố định (ví dụ 0.6). Chỉ cộng vào `reasons`, **tuyệt đối không đổi** `all_pass` hay bất kỳ check cứng nào (budget/size/stock/delivery/color/category giữ nguyên hành vi).
- Bắt buộc có đường lùi: model không tải được → bỏ qua lặng lẽ, không raise, hành vi giống như trước khi có mục này.
- Test: case có embedding → `reasons` có câu khớp phong cách; giả lập model lỗi (monkeypatch) → không exception, hành vi giống bản chưa thêm.

## 13. (Tùy chọn, rủi ro cao — chỉ làm nếu dư thời gian) PaddleOCR-VL đọc ảnh bảng size
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 10.4. Dừng ngay nếu lấn giờ Giai đoạn 3 trong `docs/ROADMAP.md`.
- `POST /shop/ocr/size-chart` (multipart ảnh) → PaddleOCR-VL lấy text → parser đơn giản theo layout bảng phổ biến → trả `SizeChart`. Không ghi ảnh ra đĩa.
- Chỉ cần đúng với layout rõ cột, không cần tổng quát hoá.

## 14. (Ưu tiên cao, rủi ro thấp) Tốc độ xử lý — Tầng 0
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.1. Làm **trước** mục 10–13, có thể làm song song với mục 1–8 vì không đổi API/kiến trúc.
- `ai/stt.py`: `compute_type="int8"` (CPU) hoặc `"float16"` (GPU), `beam_size=1`, `condition_on_previous_text=False`, giữ `vad_filter=True`.
- `ai/llm_client.py` (`AI_MODE=live`): `temperature=0`, giới hạn `max_tokens` đúng kích thước schema intent.
- Thêm đo `stt_ms`/`intent_ms` ở log debug — **chỉ log số, tuyệt đối không log nội dung transcript**.
- Không đổi `docs/api-contract.md`. Test: thời gian chạy test hiện có không tăng (tham số chỉ ảnh hưởng `AI_MODE=live`, không ảnh hưởng mock).

## 15. (Tùy chọn, rủi ro cao nhất) Tốc độ xử lý — Tầng 1: `WS /shop/transcribe/stream`
Thiết kế đầy đủ ở `docs/ARCHITECTURE.md` mục 9.2–9.3. Chỉ làm sau mục 1–8 và mục 14 đã xanh, và sau khi Giai đoạn 2 trong `docs/ROADMAP.md` READY.
- Endpoint mới theo `docs/api-contract.md` mục `WS /shop/transcribe/stream` — **thêm**, giữ nguyên `POST /shop/transcribe`.
- Nhận chunk audio nhị phân liên tục; chạy VAD để cắt thành đoạn ngắn, chạy `faster-whisper` một lần cho mỗi đoạn mới (không decode lại từ đầu buffer), gửi `partial`; im lặng dài hơn → gửi `final` rồi đóng kết nối.
- `AI_MODE=mock`: đóng kết nối với `error` thông báo không nhận giọng nói (giống hành vi `POST /shop/transcribe`), trừ `DEMO_MODE=1` → trả `final` bằng transcript mẫu.
- Không ghi audio ra đĩa, không log transcript, giữ đúng giới hạn 60 giây/10MB theo phiên.
- Test bằng `TestClient.websocket_connect`: gửi chunk giả → nhận đúng thứ tự `partial*` rồi `final`; vượt giới hạn thời gian/kích thước → `error` rồi đóng; `AI_MODE=mock` không `DEMO_MODE` → `error` ngay.
- Dừng ngay, báo lại trong `docs/tasks/codex-questions.md`, nếu thấy không kịp Giai đoạn 3 — `POST /shop/transcribe` đã đủ để nộp bài.

## 16. Theo đề thi: deploy được và "hành động thay người dùng" (xem `docs/ROADMAP.md` Giai đoạn 2.1, `docs/product.md` mục "Trải nghiệm ưu tiên")
**Ưu tiên trên mục 9–15.** Thứ tự: 16.0 → 16.1 → 16.2.
- 16.0 Sẵn sàng chạy công khai (bắt buộc):
  - `AI_MODE=live` gọi được nhà cung cấp LLM có API tương thích OpenAI qua `LLM_BASE_URL`/`LLM_MODEL_NAME`/`LLM_API_KEY` (đã có), kiểm tra với một model thật ngoài vLLM tự host.
  - Câu lạ ở `live` phải ra intent hợp lý hoặc `needs_clarification` gọn — chạy `/eval` trên model thật sẽ deploy, ghi số vào `eval/results/`.
  - Giới hạn request theo IP/`anon_id` cho `/shop/intent`, `/shop/transcribe` (trả 429 kèm câu tiếng Việt an toàn), giới hạn độ dài `text`.
  - CORS chỉ cho domain frontend (biến môi trường); `/shop/demo/drift` tắt khi `DEMO_MODE` không bật (đã có) — bản công khai không bật.
  - Thêm `Dockerfile` (hoặc tài liệu chạy) cho backend, đường dẫn `DB_PATH` trên ổ đĩa bền.
  - Qua `security-reviewer` trước khi deploy.
- 16.1 "Chuẩn bị đơn" (mô phỏng): `POST /shop/order/prepare` nhận `offer_id`, `size`, intent → chạy lại re-check rồi trả phiếu đơn (dữ kiện đều từ `core/`, không từ LLM) + cờ `simulated: true`. Không có endpoint thanh toán thật, không nhận thông tin thanh toán. Cập nhật `docs/api-contract.md` qua `docs/tasks/codex-questions.md` trước.
- 16.2 Check `trust` trong `core/` (chủ đề Chống lừa đảo): `unverified/price_anomaly` khi `price_vnd` < 50% trung vị cùng `category` trong catalog; `unverified/low_reviews` khi `review_count` < 20; `unverified/url_mismatch` khi host của `url` khác domain khai báo của shop. Chỉ ảnh hưởng nhãn cảnh báo và thứ tự (nhóm có `unverified`), không biến thành `fail`. Unit test đủ 3 luật + ca biên. Catalog thêm 1–2 sản phẩm hư cấu "đáng ngờ". Qua `correctness-reviewer` và `data-guard`.

## 17. Sửa trước khi mở PR vào main (từ review 30/11 — làm NGAY, trước mục 9–16)
Kết quả review: `correctness-reviewer` FAIL, `security-reviewer` FAIL, `data-guard` FAIL. Code tính toán đúng; còn thiếu các việc dưới. Hợp đồng đã cập nhật lên v1.1 ở `docs/api-contract.md` (nhánh `feat/frontend-agy`). Quyết định của người dùng: **giữ** nguồn thật POLIDO/MYO/ELLY, đã khai báo trong README và `AGENTS.md` luật 5.
- 17.0 Commit riêng phần `marketplaces` đang dở (`core/marketplaces.py`, `routers/marketplaces.py`, `schemas/marketplaces.py`, test) hoặc cất đi; đề xuất mục hợp đồng cho `POST /shop/marketplaces/prepare` vào `docs/tasks/codex-questions.md`. Không để file chưa commit khi báo xong.
- 17.1 `tests/core/`: thêm test trực tiếp (không qua fixture) cho Mẫu A — `total.compute` = 514000 và `check_budget(..., 500000)` → `fail/over_budget`; Mẫu B — ngực 92, `regular`, bảng size garment L=98/XL=104 → need 100, size `XL`, rồi `stock.check` với XL trắng = 0 → `fail/out_of_stock`. Thêm ca giá 419000 + ship 30000 − voucher 20000 = 429000.
- 17.2 `services/shop.py` + `services/summary.py`: chỉ gọi LLM viết tóm tắt cho offer trong `results` có `all_pass`; `rejected` và offer có `unverified` dùng template ngay, không gọi LLM (hiện tới 10 lần gọi/lượt `/shop/search`, đa số bị bỏ).
- 17.3 Giới hạn tần suất trong bộ nhớ (không thêm thư viện): theo IP + `anon_id` cho `/shop/intent`, `/shop/search`, `/shop/offers/*/recheck`, `/shop/transcribe`, `/shop/ocr/*`; vượt → 429 `{"detail": "Bạn thao tác hơi nhanh, thử lại sau vài giây nhé."}`. Ngưỡng qua biến môi trường, mặc định đủ rộng cho một người dùng thật (vd 20 lượt/phút). Test bằng `TestClient`.
- 17.4 `ai/stt.py`: semaphore giới hạn số lượt chuyển giọng nói chạy cùng lúc (mặc định 2); bận → 503 câu tiếng Việt an toàn.
- 17.5 `adapters/woocommerce.py`: cache kết quả `search` trong bộ nhớ ~60 giây theo (shop, truy vấn); recheck vẫn đọc mới. Đổi `User-Agent` thành `SaleAI/0.1 (+https://github.com/LeNhan18/SaleAI)` — không ghi email cá nhân.
- 17.6 `anon_id`: validate đúng định dạng UUID trong `Profile` và các request (thay cho chỉ kiểm độ dài); tài liệu chạy production dùng `uvicorn ... --no-access-log` để `anon_id` trên query không vào log. Không đổi hình dạng API.
- 17.7 `data/catalog/README.md`: ghi rõ catalog ở đây chỉ là hư cấu; dữ liệu thật chỉ đọc lúc chạy qua `adapters/woocommerce.py` khi `SALEAI_CATALOG=live`.
- Xong khi: test + ruff sạch, rồi chạy lại `correctness-reviewer`, `security-reviewer`, `data-guard` → PASS.

### Phát hiện khi chạy thật 01/12 (vLLM `http://100.79.95.2:8000/v1`, Qwen2.5-7B-Instruct GPTQ-Int8, `SALEAI_CATALOG=live`)
- 17.8 **Prompt intent v3 (đã sửa sẵn trong worktree, CHƯA commit)**: với v2, câu demo "nhận trước thứ Hai" bị model trả `weekday: 2` và thiếu `kind` → 502. v3 thêm bảng thứ→số và 3 ví dụ deadline đầy đủ; kiểm lại ra `weekday: 0`, đủ `kind`, 3,5 giây. Rà lại, commit, chạy `/eval` trên server thật và ghi số vào `eval/results/`.
- 17.9 `ai/llm_client.py`: vLLM này trả **HTTP 500** khi nhận `guided_json` với schema của `ParsedOutput` (có `$defs`/`$ref`); schema nhỏ không lồng thì chạy. `_unsupported` chỉ bắt 400/422 nên không rơi về đường thường → luôn 502. Sửa: lỗi 5xx ở chế độ constrained cũng rơi về `ordinary`; cân nhắc inline `$ref` trước khi gửi. Hiện chạy được với `LLM_STRUCTURED_MODE` mặc định (`off`, gửi `response_format: json_schema` — server bỏ qua nhưng prompt đủ để ra JSON sạch). Không dùng `json_object` với server này: mất 35–54 giây/lượt.
- 17.10 Đo thật: `/shop/intent` 3,4 giây, delta 1,3 giây, `/shop/search` **10,5 giây** (khi AI mock chỉ 3,4 giây) — khoảng 7 giây là gọi LLM tóm tắt cho mẫu rồi bỏ đi. Làm 17.2 trước sẽ kéo về ~3–4 giây.
- 17.11 `adapters/woocommerce.py`: `image_url` của biến thể lấy ảnh sản phẩm cha → thẻ "Áo phông in Minimal CF260729 — Màu: Đen" hiện ảnh áo trắng. Lấy ảnh của đúng biến thể nếu API có; không có thì để `image_url` của cha nhưng không được gắn với màu khác (frontend sẽ hiện "ảnh minh hoạ của sản phẩm").

## Xong khi
`python -m pytest -q && ruff check .` sạch; `uvicorn saleai.main:app` + frontend `NEXT_PUBLIC_USE_MOCKS=0` chạy được ca demo 4 bước ở mock. Câu hỏi → `docs/tasks/codex-questions.md`.
