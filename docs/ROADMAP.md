# Kế hoạch thực hiện SaleAI — từ nay tới hạn nộp

Hạn nộp: **18:00 03/12/2026** (video + slide + repo, MoMo Tech Contest 2026). Hôm nay: **30/11/2026**.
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
6. (Tuỳ thời gian còn) Bật thử `AI_MODE=live` với vLLM + Qwen2.5-7B nếu có GPU sẵn, xác nhận ca demo vẫn đúng số qua judge; nếu không kịp, **bản nộp dùng `AI_MODE=mock` vẫn hợp lệ** — sản phẩm không phụ thuộc AI thật để đúng số (xem `docs/ARCHITECTURE.md` mục 1).

**Cổng ra giai đoạn 2:** `/verify` → READY trên cả hai nhánh.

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
2. Ghim `SALEAI_TODAY=2026-12-04`, `DEMO_MODE=1`, chạy lại ca demo chủ đạo trên `main` để quay video.
3. Quay video theo đúng 4 bước trong `docs/product.md` (mục "Ca demo chủ đạo").
4. Soạn slide: vấn đề → 3 điểm ăn tiền → kiến trúc (lấy sơ đồ từ `docs/ARCHITECTURE.md` mục 2) → ca demo → chỉ số (mục "Chỉ số" trong `docs/product.md`).

## Giai đoạn 4 — Nộp bài (03/12, trước 18:00)
- Repo ở trạng thái `main` sạch (`/verify` READY), video + slide đính kèm theo yêu cầu cuộc thi.
- Dự phòng: nộp sớm hơn giờ chốt ít nhất 1–2 giờ để trừ hao sự cố mạng/máy.

## Rủi ro & phương án

| Rủi ro | Phương án |
|---|---|
| Không có GPU kịp lúc quay video | Dùng `AI_MODE=mock`; sản phẩm vẫn đúng số vì core không phụ thuộc LLM thật |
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
