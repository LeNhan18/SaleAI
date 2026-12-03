# Kế hoạch thực hiện SaleAI — từ nay tới hạn nộp

Hạn nộp chính thức: **23:59:59 03/12/2026** — mốc nội bộ **18:00 03/12** để dự phòng. Hôm nay: **30/11/2026**.

**Bài nộp theo đề thi** (techday.momo.vn/topic.html), nộp trên techday.momo.vn:
| Thành phần | Yêu cầu |
|---|---|
| Sản phẩm | **PDF hướng dẫn tối đa 1 trang A4**, có link sản phẩm chạy online để giám khảo dùng ngay (kèm tài khoản thử nếu cần đăng nhập — SaleAI không cần) |
| Mã nguồn | **.zip** toàn bộ mã nguồn; README khai báo cách chạy, công nghệ, tài sản có sẵn, thư viện mã nguồn mở, công cụ AI đã dùng |
| Slide | **PDF tối đa 10 trang**, nêu vấn đề và giải pháp; dùng luôn cho chung kết, **không sửa được sau khi nộp** |
| Video | **MP4 tối đa 3 phút**, quay sản phẩm chạy thật; phần quá 3 phút không được xem |

**Ràng buộc then chốt:** sản phẩm phải **dùng được trực tuyến, không chỉ là bản mẫu**, giám khảo tự dùng thử không phụ thuộc máy của đội, **giữ online tới hết 11/12/2026**, và **không được cập nhật bản đang chạy sau hạn nộp** (Điều 31.4). AI phải là thành phần cốt lõi.
Đề bài chi tiết từng file cho mỗi vùng đã có sẵn ở [`docs/tasks/codex-backend.md`](tasks/codex-backend.md) và [`docs/tasks/agy-frontend.md`](tasks/agy-frontend.md) — tài liệu này chỉ xếp chúng vào **mốc thời gian + cổng kiểm soát chất lượng**, không lặp lại nội dung kỹ thuật.

## 0. Trạng thái hiện tại (đã xong)
- Hợp đồng API v1.0, schema Pydantic, khung FastAPI + Next.js, catalog rỗng khung, mock data cho frontend, đề bài chi tiết cho Codex (backend) và Antigravity/agy (frontend), harness `.claude/` (hook chặn push/deploy/secret, `/verify`, `/eval`).
- Nhánh: `feat/backend-codex` (Codex), `feat/frontend-agy` (agy, đang ở nhánh này), `main` (chỉ người dùng commit docs/AGENTS/CLAUDE).

## Giai đoạn 1 — Dựng song song (30/11 → 01/12 tối)
**Mục tiêu:** mỗi agent xong hết các mục trong đề bài của mình, test xanh trong vùng của mình.

| Việc | Ai | Theo tài liệu | Xong khi |
|---|---|---|---|
| Catalog hư cấu → core → adapter → router → intent → giọng nói → tóm tắt → eval | Codex | `docs/tasks/codex-backend.md` mục 1–8 | `python -m pytest -q && ruff check .` sạch; chạy `uvicorn` ra đúng số ca demo ở mock |
| Màn chính, chip điều kiện, kết quả, mẫu bị loại, re-check, hồ sơ | agy | `docs/tasks/agy-frontend.md` mục 1–7 | `npx tsc --noEmit && npm run build` sạch; chạy hết ca demo 4 bước bằng mock trên khung 390×844 |

**Cổng ra giai đoạn 1:** mỗi agent tự `/verify` trong vùng mình trước khi báo xong; câu hỏi phát sinh ghi vào `docs/tasks/<agent>-questions.md`, không tự đổi hợp đồng API.

## Giai đoạn 2 — Tích hợp & kiểm chứng (01/12 tối → 02/12 tối)
**Mục tiêu:** backend thật nối với frontend thật (bỏ mock), toàn bộ ca demo chạy đúng số, qua review.

1. Đổi `NEXT_PUBLIC_USE_MOCKS=0`, chạy backend `AI_MODE=mock` (chưa cần GPU) + `SALEAI_TODAY=2026-12-04` + `DEMO_MODE=1`, chạy lại 4 bước ca demo trong `docs/product.md` — đối chiếu đúng từng số (tổng tiền, size, trạng thái).
2. Gọi `correctness-reviewer` soát: tổng tiền sau ship, chọn size theo bảng size, tồn kho đúng biến thể, hạn giao, áp delta, khớp schema hai phía.
3. Gọi `security-reviewer` soát: đầu vào không tin cậy (giọng nói, mô tả sản phẩm), prompt injection, dữ liệu số đo/hồ sơ, endpoint LLM không nhận từ request.
4. Gọi `data-guard` soát catalog hư cấu + luồng xoá hồ sơ SQLite.
5. Sửa phát hiện (mức ≥80% tin cậy, có `file:dòng`); chạy `/eval` đo độ chính xác intent/delta trên `eval/intent/cases.jsonl`, ghi kết quả.
6. Bật `AI_MODE=live` với LLM thật, xác nhận ca demo vẫn đúng số qua judge. **Bắt buộc**, không phải tuỳ chọn: giám khảo sẽ gõ/nói câu của chính họ, còn `AI_MODE=mock` chỉ hiểu vài câu mẫu cố định → mọi câu khác rơi vào `needs_clarification`, trái với yêu cầu "AI là thành phần cốt lõi" và "dùng thử được". `mock` chỉ còn dùng cho test và phát triển giao diện.

**Cổng ra giai đoạn 2:** `/verify` → READY trên cả hai nhánh.

## Giai đoạn 2.1 — Deploy công khai (BẮT BUỘC, ưu tiên cao nhất sau Giai đoạn 2)
Thiếu bước này thì bài nộp không đạt yêu cầu "dùng thử được" — làm trước mọi giai đoạn 2.5/2.55/2.6.

| # | Việc | Gợi ý | Ghi chú |
|---|---|---|---|
| 1 | Frontend online | Vercel (hỗ trợ Next.js sẵn, gói miễn phí đủ) | `NEXT_PUBLIC_USE_MOCKS=0`, `NEXT_PUBLIC_API_URL` trỏ backend; HTTPS bắt buộc vì trình duyệt chỉ cho dùng mic trên HTTPS |
| 2 | Backend online, chạy liên tục tới 11/12 | VM nhỏ hoặc dịch vụ chạy container (Render, Fly.io, AWS nếu đội nằm trong 200 đội nhận tài nguyên AWS/Kiro của BTC) | SQLite cần ổ đĩa bền; CORS chỉ mở cho domain frontend |
| 3 | LLM chạy thật | (a) nhà cung cấp có API tương thích OpenAI (`ai/llm_client.py` đang dùng chuẩn này) phục vụ Qwen2.5-7B-Instruct hoặc model tương đương; (b) Amazon Bedrock nếu có tài nguyên AWS — cần viết thêm adapter; (c) tự host vLLM trên GPU — đắt nếu giữ 12 ngày | Khoá API chỉ đặt ở biến môi trường backend; ghi rõ model thật đã dùng vào README |
| 4 | Giọng nói | faster-whisper `small`/`int8` trên CPU của backend; nếu chậm, thêm đường nhanh bằng Web Speech API của trình duyệt (xem `docs/product.md` mục trải nghiệm) | Luôn giữ ô gõ chữ cho máy không có mic |
| 5 | Bảo vệ endpoint công khai | Giới hạn số request theo IP/`anon_id` cho `/shop/intent`, `/shop/transcribe`; giới hạn độ dài câu | Endpoint gọi LLM trả phí → không giới hạn là có thể bị đốt chi phí; qua `security-reviewer` |
| 6 | Tắt `DEMO_MODE` trên bản công khai | `/shop/demo/drift` ghi đè giá/tồn kho **dùng chung cho mọi người** → một giám khảo bấm drift làm sai kết quả của giám khảo khác | Muốn giữ màn "giá vừa đổi" thì làm drift theo từng phiên, hoặc chỉ dùng khi quay video |
| 7 | Ngày "hôm nay" | **Không** ghim `SALEAI_TODAY` trên bản công khai (giám khảo thử từ 04/12 tới 11/12, hạn giao phải tính theo ngày thật); chỉ ghim khi quay video | Catalog dùng `eta_days` tương đối nên vẫn đúng mọi ngày |
| 8 | Kiểm tra từ máy khác, mạng khác | Mở link trên điện thoại 4G, chạy hết ca demo + 5 câu tự nghĩ ngoài ca demo | Nếu câu lạ hỏng → sửa prompt/catalog trước khi đóng băng |
| 9 | Đóng băng sau hạn nộp | Sau 23:59 03/12 không deploy lại, không đổi biến môi trường; chỉ theo dõi uptime tới hết 11/12 | Điều 31.4: cập nhật bản đang chạy sau hạn là vi phạm |

**Cổng ra:** link công khai chạy được ca demo + câu tự do từ một thiết bị không phải của đội.

## Giai đoạn 2.5 — Điểm nhấn thi đấu (tùy chọn, chỉ làm sau khi Giai đoạn 2 READY)
Ba tính năng ở [`docs/product.md`](product.md) mục "Điểm nhấn để thắng cuộc thi". **Không chặn nộp bài** — bỏ qua an toàn nếu hết thời gian.

| Việc | Ai | Ghi chú |
|---|---|---|
| "Soi sai của AI thường" — khối so sánh tĩnh trong kết quả | agy | Chỉ UI, 1–2 câu minh họa viết sẵn, ghi rõ "ví dụ minh họa" |
| `momo_voucher_vnd` (mock, optional) trừ vào `total_vnd` | Codex (schema+core) → agy (hiện dòng giảm giá) | Đổi `docs/api-contract.md` trước (field optional, không phá response cũ) qua `correctness-reviewer` duyệt |
| "Đã tránh N đơn sai" từ `rejected.length` | agy | Không đổi backend |

**Cổng ra:** chỉ merge vào `main` nếu không làm vỡ 4 ca bắt buộc trong `CLAUDE.md` mục Testing và ca demo 4 bước trong `docs/product.md`; đổi schema phải qua `correctness-reviewer` vì `momo_voucher_vnd` chạm `core/total.py`.

## Giai đoạn 2.55 — Tốc độ xử lý giọng nói (tùy chọn, ưu tiên cao hơn 2.6 vì ảnh hưởng cảm nhận "AI hiểu ngay")
Thiết kế ở [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) mục 9. Chỉ làm sau Giai đoạn 2 READY.

| # | Việc | Ai | Rủi ro | Ghi chú |
|---|---|---|---|---|
| 1 | Tầng 0 — chỉnh tham số `faster-whisper`/vLLM | Codex | Thấp | Không đổi API, luôn nên làm |
| 2 | Tầng 1 — `WS /shop/transcribe/stream` theo đoạn | Codex | Cao nhất toàn roadmap | Dừng ngay nếu lấn giờ Giai đoạn 3; `POST /shop/transcribe` vẫn là đường an toàn |
| 3 | Tầng 1 — ghi chunk + voice orb phản ứng + speculative `/shop/intent` | agy | Trung bình (thuần frontend, không đổi hợp đồng `/shop/intent`) | Gắn với mục 0 (voice orb) ở `docs/tasks/agy-frontend.md` |

**Cổng ra:** việc 1 luôn làm trước; việc 2–3 chỉ làm nếu còn dư thời gian, mỗi việc một commit, `/verify` xanh; việc 2 chạm `routers/`/`ai/` nên qua `correctness-reviewer` hoặc `security-reviewer` nếu đụng xử lý audio.

## Giai đoạn 2.6 — Sáng tạo kỹ thuật (tùy chọn, ưu tiên thấp hơn 2.5)
Bốn hướng ở [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) mục 9 / [`docs/product.md`](product.md) mục "Điểm nhấn sáng tạo kỹ thuật". **Chỉ làm sau khi Giai đoạn 2 READY và còn dư thời gian trước 02/12 tối.** Tất cả thuộc `backend/**` — việc của Codex.

| # | Việc | Rủi ro | Ghi chú |
|---|---|---|---|
| 1 | Constrained decoding (`guided_json`) trong `ai/llm_client.py` | Thấp | Có đường lùi nếu vLLM không hỗ trợ |
| 2 | Bộ test đối nghịch cho judge (`eval/judge/`) | Thấp | Không đụng luồng demo, không cần GPU |
| 3 | So khớp ngữ nghĩa embedding trong `core/match.py` | Trung bình | Chỉ ảnh hưởng điểm xếp hạng, không chạm lọc cứng; cần `correctness-reviewer` duyệt kỹ vì chạm `core/` |
| 4 | PaddleOCR-VL đọc ảnh bảng size | Cao | Chỉ làm nếu dư ít nhất 1 ngày; dừng ngay nếu lấn giờ Giai đoạn 3 |

**Cổng ra:** làm theo đúng thứ tự 1→4, dừng bất cứ lúc nào nếu ảnh hưởng tới hạn; mỗi việc một commit, `/verify` xanh trước khi làm việc kế tiếp; việc 3–4 phải qua `correctness-reviewer` vì chạm `core/`.

## Giai đoạn 3 — Hợp nhất & chuẩn bị nộp (02/12 tối → 03/12 trưa)
1. Người dùng (Lê) tự merge `feat/backend-codex` và `feat/frontend-agy` vào `main` sau khi cả hai `/verify` READY (agent không tự push/merge — luật cứng `AGENTS.md`).
2. Ghim `SALEAI_TODAY=2026-12-04`, `DEMO_MODE=1` trên một bản chạy riêng (không phải bản công khai), chạy lại ca demo chủ đạo trên `main` để quay video.
3. Quay video **≤ 3 phút, MP4**, quay sản phẩm chạy thật theo 4 bước trong `docs/product.md` (mục "Ca demo chủ đạo"). Gợi ý nhịp: 0:00–0:20 vấn đề · 0:20–2:20 demo 4 bước · 2:20–3:00 kiến trúc kiểm chứng + link dùng thử.
4. Slide **≤ 10 trang, PDF** (dùng luôn cho chung kết, không sửa được): vấn đề → người dùng mục tiêu → giải pháp → demo (ảnh chụp) → kiến trúc "AI hiểu, code kiểm chứng" (`docs/ARCHITECTURE.md` mục 2) → điểm sáng tạo → số đo (eval intent, tỷ lệ judge chặn bịa số, độ trễ) → tác động & mở rộng → lộ trình.
5. PDF hướng dẫn **1 trang A4**: link sản phẩm, 3 câu mẫu để thử ngay, cách nói/gõ, cách đổi yêu cầu giữa chừng, cách xoá dữ liệu; ghi rõ "không cần đăng nhập".
6. Rà README theo đúng yêu cầu đề thi (đã có mục khai báo dữ liệu, công nghệ, thư viện, tài sản có sẵn, công cụ AI) — rà lại mục "Tài sản có sẵn" nếu có thêm thư viện/khung dựng sẵn trước khi nộp.

## Giai đoạn 4 — Nộp bài (03/12, mốc nội bộ 18:00, hạn chót 23:59:59)
- `main` sạch (`/verify` READY), tạo .zip mã nguồn **không kèm** `.env`, `.venv/`, `node_modules/`, `.next/`, file DB.
- Nộp đủ 4 thành phần trên techday.momo.vn; chỉ bài nộp gần nhất trước hạn được chấm.
- Sau khi nộp: đóng băng bản online (Giai đoạn 2.1 việc 9).

## Giai đoạn 5 — Nếu vào top 5 (công bố 08/12, chung kết trực tiếp 11/12 tại The Adora Premium, Q.7, TP.HCM)
- Xác nhận tham dự trong hạn BTC báo; **đủ mọi thành viên có mặt**.
- Thuyết trình dựa trên đúng slide đã nộp; chuẩn bị demo trực tiếp + **video dự phòng** khi mạng hội trường yếu.
- Chia vai trả lời giám khảo (CTO, Head of AI & Data, kỹ sư AI/phần mềm của MoMo): người trả lời kiến trúc kiểm chứng và chống bịa số, người trả lời AI/độ chính xác/độ trễ, người trả lời tác động và mở rộng cho MoMo.
- Chuẩn bị sẵn câu hỏi khó: vì sao không dùng dữ liệu sàn thật; sai số chọn size; chi phí chạy LLM ở quy mô lớn; quyền riêng tư số đo cơ thể; tích hợp vào app MoMo thế nào.

## Rủi ro & phương án

| Rủi ro | Phương án |
|---|---|
| Không có GPU để tự host LLM | Dùng nhà cung cấp LLM có API tương thích OpenAI hoặc Bedrock (Giai đoạn 2.1 việc 3); `AI_MODE=mock` **không** đủ cho bản nộp |
| Bản online sập trong thời gian chấm (04/12–11/12) | Theo dõi uptime hằng ngày; dùng dịch vụ tự khởi động lại; không deploy lại sau hạn (chỉ được khởi động lại đúng bản đã nộp) |
| Giám khảo hỏi sản phẩm ngoài catalog (giày, điện thoại…) | Câu trả lời rõ ràng "bản demo chỉ có quần áo của shop hư cấu" kèm câu mẫu gợi ý, không im lặng hay lỗi |
| faster-whisper chậm/lỗi trên máy Windows | P0 vẫn chạy bằng gõ chữ (text input luôn có sẵn theo `agy-frontend.md` mục 1) |
| Hai nhánh đụng hợp đồng API khi tích hợp | Hợp đồng là nguồn chuẩn (`docs/api-contract.md`), đổi phải qua `docs/tasks/<agent>-questions.md` + người dùng duyệt, không agent nào tự sửa |
| PaddleOCR-VL / tìm theo ảnh chưa làm kịp | Đã là P1 trong `docs/product.md`, không nằm trong "Xong khi" — bỏ qua an toàn |
| Review phát hiện lỗi sát giờ nộp | Ưu tiên sửa đúng 4 ca bắt buộc trong `CLAUDE.md` mục Testing trước, lỗi nhỏ khác ghi vào `.claude/BUGS.md` để biết nhưng không chặn nộp |

## Definition of Done tổng thể
- [ ] 4 ca bắt buộc trong `CLAUDE.md` mục Testing xanh (Mẫu A fail budget, Mẫu B fail stock, hạn thứ Hai, delta chỉ đổi `color`).
- [ ] Ca demo 4 bước trong `docs/product.md` chạy đúng số trên `main`, `AI_MODE=mock`, `SALEAI_TODAY=2026-12-04`.
- [ ] `backend`: `pytest` + `ruff check .` sạch. `frontend`: `tsc --noEmit` + `npm run build` sạch.
- [ ] `correctness-reviewer`, `security-reviewer`, `data-guard` đã chạy ít nhất một lần trên diff cuối, không còn phát hiện mức quan trọng.
- [ ] `/eval` đã chạy, kết quả ghi lại (không cần đạt ngưỡng cụ thể, chỉ cần có số để nói trong slide).
- [ ] Không có `.env` bị commit, không có shop thật trong catalog, không log transcript/số đo.
- [ ] Link công khai chạy `AI_MODE=live`, dùng được từ điện thoại khác mạng, không cần đăng nhập.
- [ ] Đủ 4 thành phần: PDF hướng dẫn 1 trang, .zip mã nguồn, slide ≤10 trang PDF, video ≤3 phút MP4.
- [ ] README đủ mục "Tài sản có sẵn" và "Công cụ AI đã dùng", khớp thực tế.
