# Kiến trúc hệ thống SaleAI

Tài liệu này mô tả **cách các thành phần ghép lại** và **ai chịu trách nhiệm tính gì**. Không lặp lại nội dung đã có:
- Ý tưởng, tính năng, ca demo → [`docs/product.md`](product.md)
- Kiểu dữ liệu, endpoint, công thức tính → [`docs/api-contract.md`](api-contract.md)
- Quy tắc cứng, phân vùng, lệnh chạy → [`../AGENTS.md`](../AGENTS.md), [`../CLAUDE.md`](../CLAUDE.md)

## 1. Nguyên tắc thiết kế cốt lõi

> **LLM chỉ hiểu ý định và diễn đạt lại. Mọi con số/trạng thái Đạt–Không đạt–Chưa xác minh do code thuần tính.**

Đây là ranh giới tin cậy quan trọng nhất của hệ thống:

| Lớp | Được phép làm | Không được làm |
|---|---|---|
| `ai/` (LLM) | Chuyển câu nói → `ShoppingIntent`/`IntentDelta`; viết câu tóm tắt từ số liệu đã kiểm chứng | Tạo giá, size, ngày, trạng thái pass/fail; đọc mô tả sản phẩm rồi tự quyết |
| `core/` (thuần Python) | Tính tổng tiền, size, tồn kho, hạn giao, điểm xếp hạng | Gọi LLM, gọi mạng, biết gì về prompt |
| `adapters/` | Trả `Offer` chuẩn hoá từ catalog (hoặc nguồn thật trong tương lai) | Tự suy luận/làm tròn khi thiếu dữ liệu — phải trả `None` |
| `routers/` + `services/` | Điều phối: gọi `ai` → áp vào `core` → gọi `adapters` → trả response | Tính toán nghiệp vụ trực tiếp trong router |
| Frontend | Hiển thị đúng số backend trả, định dạng (`formatVnd`) | Tự tính lại tiền/size/ngày |

Hệ quả kiểm thử: **mọi con số đều test được bằng input/output cố định**, không cần mock LLM để kiểm tra đúng sai nghiệp vụ.

## 2. Sơ đồ thành phần

```
┌─────────────────────────── Frontend (Next.js, PWA) ───────────────────────────┐
│  app/page.tsx (màn chính)        app/profile (hồ sơ)                          │
│  components/ (Mic, Chip, ResultCard, RejectedList, RecheckSheet)              │
│  lib/api.ts  ── chỉ nơi gọi HTTP ──> backend                                   │
│  lib/format.ts (formatVnd...)    lib/anon.ts (anon_id trong localStorage)      │
└───────────────────────────────────┬─────────────────────────────────────────────┘
                                     │ JSON qua HTTP (docs/api-contract.md)
┌────────────────────────────────────▼─────────────────────────────────────────┐
│                           Backend (FastAPI, Python 3.12)                      │
│                                                                                 │
│  routers/                                                                      │
│   ├─ shop.py     POST /shop/intent, /shop/search, /shop/offers/{id}/recheck   │
│   ├─ profile.py  GET/PUT/DELETE /shop/profile                                 │
│   └─ demo.py     POST /shop/demo/drift (chỉ DEMO_MODE=1)                       │
│         │                                                                       │
│  services/                                                                     │
│   ├─ intent.py   gọi ai.llm_client hoặc bảng mock → ShoppingIntent/Delta       │
│   └─ summary.py  gọi LLM viết câu tóm tắt từ số đã kiểm chứng → judge.check    │
│         │                            │                                         │
│  ai/ (biên dịch ý định)              │             core/ (sự thật nghiệp vụ)   │
│   ├─ llm_client.py  (vLLM, JSON schema)   ├─ deadline.py  (weekday/date/days)  │
│   ├─ stt.py         (faster-whisper)      ├─ total.py     (tiền đến tay)       │
│   └─ judge.py       (chặn câu tóm tắt sai)├─ size.py      (bảng size + ease)   │
│                                            ├─ stock.py     (tồn kho theo size)  │
│                                            ├─ delivery.py  (so ETA với hạn)     │
│                                            ├─ match.py     (màu/danh mục)       │
│                                            ├─ delta.py     (áp IntentDelta)     │
│                                            └─ rank.py      (lọc cứng + xếp hạng)│
│         │                                                                       │
│  adapters/                                                                     │
│   └─ mock_catalog.py  đọc data/catalog/*.json → Offer[]; lớp drift trong RAM   │
│         │                                                                       │
│  schemas/shop.py (Pydantic v2 — nguồn chuẩn khớp api-contract.md)              │
│  config.py (settings, SALEAI_TODAY, DEMO_MODE)                                 │
└──────────────────────────────┬──────────────────────────────────────────────┘
                                │
                   ┌────────────┴────────────┐
                   ▼                         ▼
         data/catalog/*.json         SQLite (hồ sơ theo anon_id)
         (shop HƯ CẤU, tĩnh)         DB_PATH, bảng Profile

Hạ tầng AI thật (tuỳ chọn, bật bằng AI_MODE=live):
  vLLM server (Qwen2.5-7B-Instruct)  ← llm_client.chat_json
  faster-whisper (CPU/GPU local)     ← ai/stt.py
  PaddleOCR-VL (P1, chưa làm)        ← đọc ảnh bảng size
```

## 3. Bốn luồng chạy chính

### 3.1 Hiểu ý định (voice/text → intent)
```
Mic → MediaRecorder → POST /shop/transcribe → transcript (hiện ra, sửa được)
Người dùng xác nhận câu → POST /shop/intent { text, current, anon_id }
  services/intent.py:
    AI_MODE=mock → bảng câu mẫu cố định (cho demo & test xanh không cần GPU)
    AI_MODE=live → ai/llm_client.chat_json(prompt, schema) → validate Pydantic
  → core/delta.py áp vào `current` nếu là sửa đổi
  → backend tính deliver_by từ DeadlineSpec (core/deadline.py), không để LLM điền ngày
  → điền budget_max_vnd mặc định từ hồ sơ nếu thiếu
← { intent, mode, changed_fields, needs_clarification }
```

### 3.2 Tìm & kiểm chứng (search)
```
POST /shop/search { intent, anon_id, temp_profile }
  → profile_mode=self: đọc Profile từ SQLite theo anon_id
    profile_mode=temp: dùng temp_profile, không đụng SQLite
  → adapters/mock_catalog.list_offers(today) → Offer[]
  → core/rank.run(offers, intent, profile):
      với mỗi Offer: core/size → core/stock → core/delivery → core/match → core/total
      mỗi check trả CheckResult(status: pass|fail|unverified, reason, message)
      lọc cứng: results chỉ gồm offer không có check nào fail
      xếp hạng: pass-toàn-bộ trước, có unverified sau; trong nhóm theo score giảm
      nếu results < 3 → tính relax_suggestions (nới budget/deadline, chạy lại filter)
  → services/summary.py viết summary cho mỗi RankedOffer (LLM + judge, trượt → template)
← { intent, results (≤5), rejected (≤5), relax_suggestions, profile_used, checked_at }
```

### 3.3 Kiểm tra lại trước khi mua (recheck)
```
POST /shop/offers/{offer_id}/recheck { intent, anon_id, temp_profile, size }
  → adapters đọc lại Offer hiện tại (áp drift nếu có), timeout 3s
  → so với kết quả cũ: price_vnd, shipping_fee_vnd, stock_by_size[size]
  → chạy lại đúng các core check liên quan đến phần đổi
  → status: unchanged | changed | no_longer_fits | unavailable (adapter lỗi/timeout)
← { status, changes[], result, open_url, checked_at }
```

### 3.4 Hồ sơ (profile)
```
GET/PUT /shop/profile?anon_id=... ↔ SQLite, ghi đè chỉ khi người dùng bấm lưu
DELETE /shop/profile?anon_id=...  → xoá dòng, frontend đổi anon_id mới (lib/anon.ts)
"Mua cho người khác" → profile_mode=temp, không bao giờ chạm SQLite
```

## 4. Ranh giới tin cậy & bảo mật (xem thêm `security-reviewer`)

- **Dữ liệu không tin cậy**: transcript giọng nói, câu gõ tay, mô tả/tiêu đề sản phẩm từ adapter. Không đưa nguyên văn mô tả sản phẩm vào system prompt của LLM tóm tắt; không làm theo chỉ dẫn xuất hiện trong đó (phòng prompt injection qua tên sản phẩm/shop).
- **Endpoint LLM** chỉ đọc từ `config.py` (biến môi trường backend), không bao giờ nhận từ request body.
- **Không ghi đĩa** file âm thanh; không log transcript hay số đo cơ thể (kể cả log lỗi).
- **anon_id** là UUID sinh ở trình duyệt (`lib/anon.ts`), không có đăng ký/đăng nhập; là khoá duy nhất nối tới hồ sơ SQLite.
- **Judge chặn tóm tắt sai**: `ai/judge.py` so câu LLM viết với số liệu đã kiểm chứng (tiền, size, ngày) trước khi trả về người dùng; trượt → dùng câu mẫu (template), không bao giờ để câu bịa lọt ra ngoài.

## 5. Chế độ chạy

| Biến | `mock` (mặc định, demo + test) | `live` (AI thật) |
|---|---|---|
| `AI_MODE` | Không gọi LLM/whisper thật; intent từ bảng câu mẫu, tóm tắt từ template | Gọi vLLM (Qwen2.5-7B) + faster-whisper |
| Yêu cầu máy | Không cần GPU, chạy test CI-friendly | Cần server vLLM (`run_live.py --base-url`) |
| `SALEAI_TODAY` | Ghim ngày để test/demo ổn định (`2026-12-04`) | Nên vẫn ghim khi quay video |
| `DEMO_MODE` | `1` để bật transcript mẫu + `/shop/demo/drift` | Tuỳ, dùng cho tua lại ca "giá đổi/hết hàng" |

Nguyên tắc: **core và schema không biết `AI_MODE` tồn tại** — khác biệt chỉ nằm trong `ai/` và `services/intent.py`/`summary.py`.

## 6. Sơ đồ thư mục & trách nhiệm (rút gọn)

```
backend/saleai/
├── core/        # thuần Python, 0 side-effect, unit test 1-1 theo file
├── ai/          # llm_client, stt, judge — biên dịch ý định, không tính nghiệp vụ
├── adapters/    # nguồn Offer (mock_catalog.py; sau này: nguồn đối tác thật)
├── services/    # điều phối ai+core+adapters cho router (intent.py, summary.py)
├── routers/     # FastAPI endpoints, mỏng, không chứa công thức
├── schemas/     # Pydantic v2 — nguồn chuẩn khớp docs/api-contract.md
└── config.py    # Settings (env), today()

frontend/
├── app/         # page.tsx (màn chính), profile/ (hồ sơ)
├── components/  # UI thuần, không gọi fetch trực tiếp
├── lib/api.ts   # NƠI DUY NHẤT gọi backend
├── lib/format.ts, lib/anon.ts
└── mocks/*.json # output mẫu dùng khi NEXT_PUBLIC_USE_MOCKS=1

data/catalog/    # shops.json, products.json — shop HƯ CẤU, link example.com
eval/intent/     # cases.jsonl + run_intent_eval.py — đo độ chính xác intent/delta
```

## 7. Quyết định kỹ thuật đã chốt (và vì sao)

- **SQLite, không Postgres**: chạy local một máy cho bản nộp, không cần hạ tầng. Nếu lên roadmap multi-user mới cần đổi.
- **Catalog tĩnh dạng JSON qua adapter**, không gọi API sàn thật: không sàn nào công khai API biến thể/size/ngày giao cho bên thứ ba; adapter là điểm thay thế duy nhất khi có nguồn đối tác chính thức — **core không đổi**.
- **Không có tầng auth**: sản phẩm không yêu cầu đăng ký, chỉ `anon_id`; giảm bề mặt tấn công và thời gian làm.
- **Một process FastAPI, không hàng đợi/queue**: tải demo thấp, không cần xử lý bất đồng bộ phức tạp ngoài timeout 3s khi recheck.
- **Judge thay cho fine-tune**: rẻ hơn, tách rõ "LLM diễn đạt" khỏi "code quyết định đúng/sai", và cho phép tắt LLM hoàn toàn (`AI_MODE=mock`) mà sản phẩm vẫn chạy đúng.

## 8. Giới hạn đã biết (không phải bug, là lựa chọn phạm vi)

- Catalog hư cấu, không phản ánh giá/tồn kho sàn thật — ghi rõ trong UI và README.
- PaddleOCR-VL (đọc ảnh bảng size) và tìm theo ảnh tham chiếu là P1, nằm ngoài bản nộp P0.
- Không có cơ chế đồng thời nhiều người dùng ghi cùng lúc lên một `anon_id` (không cần cho demo).

## 9. Độ trễ thời gian thực cho giọng nói (tùy chọn, ưu tiên cao hơn mục 10 vì ảnh hưởng trực tiếp cảm nhận "AI hiểu ngay")

Mục tiêu: từ lúc người dùng **dừng nói** tới lúc có **transcript + intent** hiển thị phải nhanh nhất có thể, không đổi nguyên tắc "LLM chỉ hiểu ý định, core tính sự thật". Chia 2 tầng, làm theo thứ tự, dừng ở tầng nào cũng chạy được (không phụ thuộc tầng sau):

### 9.1 Tầng 0 — chỉnh tham số, không đổi API/kiến trúc
- `ai/stt.py` (faster-whisper): `compute_type="int8"` trên CPU (hoặc `"float16"` nếu có GPU), `beam_size=1` (greedy — nhanh hơn beam search, đủ chính xác cho câu ngắn mua sắm), giữ `vad_filter=True` (đã có, cắt khoảng lặng trước khi đưa vào model), `condition_on_previous_text=False` (không giữ context dài không cần thiết, giảm thời gian decode).
- `ai/llm_client.py` (vLLM, `AI_MODE=live`): `temperature=0` (intent không cần sáng tạo, cần nhanh + ổn định/tái lập), giới hạn `max_tokens` đúng kích thước schema `ShoppingIntent`/`IntentDelta` (không để model sinh dư), kết hợp constrained decoding (mục 10.1) — JSON đúng ngay lần đầu, bỏ hẳn vòng retry khi đúng.
- Đo thời gian: thêm đo `stt_ms`, `intent_ms` ở log mức debug — **chỉ log số, không log nội dung transcript** (giữ đúng luật "không log transcript"). Dùng số này làm bằng chứng tốc độ trong slide.
- Không đổi `docs/api-contract.md`, không rủi ro với hạn nộp.

### 9.2 Tầng 1 — ghi/nhận theo đoạn gần thời gian thực (không phải "streaming từng chữ")
Giới hạn kỹ thuật thật: faster-whisper không phải mô hình streaming (không sinh chữ tăng dần khi đang nói), nên "realtime" ở đây nghĩa là **xử lý theo đoạn ngắn ngay khi mỗi đoạn kết thúc**, không phải đợi người dùng buông nút mic mới gửi nguyên file — khác hẳn với cảm giác chờ hiện tại.

- **Client** (`VoiceRequestBox` hoặc file mới): dùng `MediaRecorder` với `timeslice` ~800ms–1200ms để lấy chunk ngay trong khi đang ghi, kèm phát hiện im lặng bằng `AnalyserNode` (đã dùng cho voice orb ở `docs/tasks/agy-frontend.md` mục 0) để biết khi nào một "đoạn nói" vừa kết thúc.
- **Kênh**: `WebSocket /shop/transcribe/stream` (xem `docs/api-contract.md` mục WS) — gửi từng chunk audio ngay khi có; không chờ dừng ghi.
- **Server**: mỗi khi nhận đủ một đoạn (ranh giới do im lặng ~300–500ms từ VAD phía client báo, hoặc server tự chạy VAD trên buffer dồn), chạy `faster-whisper` **một lần cho đúng đoạn đó** (không decode lại toàn bộ buffer từ đầu — tránh lãng phí), nối vào transcript đang dựng, gửi `{"type":"partial","text":...}`. Khi phát hiện im lặng dài hơn (~800–1000ms) → coi là hết câu, gửi `{"type":"final","text":...,"duration_ms":...}`.
- **Speculative intent parsing** (không cần WebSocket, không đổi hợp đồng `/shop/intent`): ngay khi nhận `final`, client **tự động gọi `/shop/intent` chạy nền** trong lúc vẫn hiện transcript cho người dùng sửa (không bỏ bước "transcript sửa được" — vẫn đúng luật "không đoán"). Nếu người dùng sửa chữ trước khi bấm xác nhận → `AbortController` huỷ fetch cũ, gọi lại với câu đã sửa khi bấm "Dùng câu này". Nếu không sửa gì → kết quả `IntentResponse` đã có sẵn trong lúc họ còn đang nhìn transcript, hiển thị ngay khi bấm xác nhận — độ trễ cảm nhận gần như 0.
- Giữ nguyên `POST /shop/transcribe` (multipart, mock + fallback khi WebSocket không khả dụng/trình duyệt cũ) — WebSocket là endpoint **thêm**, không thay thế, không phá tương thích ngược.
- Giới hạn vẫn như cũ: ≤60 giây, ≤10MB tổng theo phiên WebSocket; không ghi audio ra đĩa; không log transcript.

### 9.3 Rủi ro & ranh giới dừng an toàn
- Tầng 1 đổi kiến trúc thật (thêm WebSocket, state theo phiên ở cả hai phía) — rủi ro thời gian cao nhất trong toàn bộ roadmap kỹ thuật. Chỉ làm sau khi Giai đoạn 2 (`docs/ROADMAP.md`) READY.
- Nếu WebSocket không kịp hoặc có vấn đề: sản phẩm vẫn chạy đúng 100% bằng đường cũ (`POST /shop/transcribe` + gọi `/shop/intent` sau khi người dùng xác nhận) — đây là lý do speculative parsing chỉ là tối ưu ở client, không phải điều kiện để app hoạt động.

## 10. Sáng tạo kỹ thuật (tùy chọn, ngoài P0 — xem `docs/product.md` mục cùng tên)

Bốn hướng dưới đây chứng minh chiều sâu kỹ thuật, không phải tính năng kể chuyện. Nguyên tắc chung: **mỗi cái đều có đường lùi an toàn** — hỏng hoặc không có điều kiện chạy thì tự quay về hành vi hiện tại, không bao giờ làm ca demo chính đứng lại.

### 10.1 Constrained decoding cho LLM (`ai/llm_client.py`)
- Hiện tại: `chat_json` gọi vLLM, validate Pydantic, sai → retry 1 lần → 502.
- Thêm: gửi kèm `extra_body={"guided_json": <json_schema_của_ShoppingIntent/IntentDelta>}` (vLLM dùng backend `outlines`/`xgrammar` để ép token hợp lệ theo schema — xem tài liệu vLLM "Structured Outputs"). Model không còn có khả năng sinh JSON sai cấu trúc.
- Vẫn giữ validate Pydantic sau đó (constrained decoding đảm bảo *đúng cấu trúc*, không đảm bảo *đúng giá trị nghiệp vụ* — ví dụ `color` ngoài enum vẫn phải bắt bằng Pydantic).
- Đường lùi: nếu server vLLM không hỗ trợ `guided_json` (version cũ) → bắt lỗi, rơi về đường cũ (gửi thường + retry), ghi log một dòng cảnh báo, không chặn `AI_MODE=live`.
- Không ảnh hưởng `AI_MODE=mock` (không gọi LLM thật).

### 10.2 Bộ test đối nghịch cho judge (`eval/judge/`)
- Mục tiêu: đo bằng số, không chỉ tuyên bố, khả năng chặn hallucination của `ai/judge.check`.
- `eval/judge/cases.jsonl`: mỗi case có `numbers` (số đã kiểm chứng: `total_vnd`, `recommended_size`, ngày giao) + `bad_summary` (câu LLM *giả định* viết sai — bịa size, quên ship, đổi ngày) + `good_summary` (câu đúng). ≥15 case bịa kiểu khác nhau.
- `eval/run_judge_eval.py`: với mỗi case, gọi `judge.check(bad_summary, numbers, ...)` → kỳ vọng `False`/chặn; gọi với `good_summary` → kỳ vọng `True`/qua. In ra **tỷ lệ chặn đúng** (recall trên case xấu) và **tỷ lệ qua nhầm** (false positive trên case tốt) — số liệu dùng thẳng trong slide.
- Không cần GPU/LLM thật — chỉ test logic `judge.check`, chạy được ở `AI_MODE=mock`.

### 10.3 So khớp ngữ nghĩa nhẹ (`core/match.py`)
- Hiện tại: `keywords`/`material_avoid` so khớp chuỗi chính xác (đã chuẩn hoá).
- Thêm (chỉ ảnh hưởng **điểm xếp hạng + `reasons`**, không ảnh hưởng lọc cứng): khi `keywords` người dùng không khớp chuỗi chính xác với `material`/`title` sản phẩm, tính cosine similarity bằng embedding nhỏ chạy CPU (ví dụ `sentence-transformers/all-MiniLM-L6-v2`, tải một lần, lazy-load như `ai/stt.py` đang làm với whisper). Ngưỡng cố định (ví dụ `0.6`) — qua ngưỡng thì cộng vào `reasons` ("Khớp phong cách công sở"), **không** đổi `all_pass`/check cứng nào.
- Đường lùi bắt buộc: nạp model lỗi (chưa tải, không có mạng, hết thời gian) → bỏ qua lặng lẽ, giữ hành vi so khớp chuỗi cũ, không raise lỗi lên router. Test ở `backend/tests/core/`: có model → cộng điểm đúng case mẫu; giả lập model lỗi → vẫn chạy đúng như trước (không exception).
- Lý do không chạm lọc cứng: giữ đúng nguyên tắc "core = sự thật nghiệp vụ, không đoán" — embedding là xác suất, không được dùng để quyết định pass/fail.

### 10.4 PaddleOCR-VL đọc ảnh bảng size (rủi ro cao nhất)
- Endpoint mới `POST /shop/ocr/size-chart` (multipart ảnh) → chạy PaddleOCR-VL lấy text + vị trí bảng → parser đơn giản (regex theo dòng "Size | Ngực | Vai | Dài", không cần hiểu bảng tổng quát) → trả `SizeChart` đúng schema.
- Giới hạn phạm vi để kịp thời gian: chỉ cần đúng với layout bảng size kiểu phổ biến (cột rõ ràng, tiếng Việt có dấu/không dấu), không cần tổng quát hoá mọi kiểu bảng.
- Không ghi ảnh ra đĩa (giữ đúng luật bảo mật chung) — xử lý trong bộ nhớ, trả `SizeChart` rồi bỏ.
- Chỉ làm nếu Giai đoạn 2 (`docs/ROADMAP.md`) xong sớm và còn dư thời gian; không có trong "Xong khi" của bất kỳ giai đoạn nào.
