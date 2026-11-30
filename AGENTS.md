# AGENTS.md — luật chung cho mọi agent (Codex, Antigravity, Claude Code)

Đọc trước: `CLAUDE.md` (kiến trúc, lệnh), `docs/product.md` (ca demo), `docs/api-contract.md` (hợp đồng API), đề bài của mình trong `docs/tasks/`.

## Phân vùng — chỉ sửa trong vùng của mình
| Vùng | Chủ | Nhánh |
|---|---|---|
| `backend/**`, `data/**`, `eval/**` | Codex | `feat/backend-codex` |
| `frontend/**` | Antigravity (agy) | `feat/frontend-agy` |
| `docs/api-contract.md`, `docs/product.md`, `AGENTS.md`, `CLAUDE.md`, `README.md`, `.claude/**` | Lê (người) | `main` |

Agent không sửa vùng của người khác. Cần đổi hợp đồng → ghi đề xuất vào `docs/tasks/<agent>-questions.md` (file duy nhất ngoài vùng được phép ghi), rồi làm tiếp phần không bị chặn.

## Luật cứng
1. Chỉ làm trên nhánh của mình; không commit vào `main`, không `git push`, không merge, không deploy.
2. Không đọc hoặc tạo `.env`. Test và dựng UI luôn ở `AI_MODE=mock` / `NEXT_PUBLIC_USE_MOCKS=1`.
3. Mọi con số (tiền, size, ngày) và mọi trạng thái `pass/fail/unverified` do `backend/saleai/core/` tính, có unit test. LLM chỉ ra `ShoppingIntent`/`IntentDelta` và câu tóm tắt đã qua judge. Frontend chỉ hiển thị số backend trả, không tự tính.
4. Thiếu dữ kiện → `unverified`, không đoán, không làm tròn rủi ro.
5. Catalog chỉ gồm shop **hư cấu**, tên có "(HƯ CẤU)", link `https://example.com/saleai-demo/...`. Không cào/không chép dữ liệu sàn thật.
6. Không lưu file âm thanh, không log transcript/số đo. Frontend chỉ lưu `anon_id` trong localStorage.
7. Không thêm thư viện nếu không thật cần; nếu thêm, ghi lý do trong mô tả commit.
8. Trước khi báo xong phải sạch:
   - backend: `cd backend && python -m pytest -q && ruff check .`
   - frontend: `cd frontend && npx tsc --noEmit && npm run build`
9. Commit nhỏ, mô tả tiếng Việt, mỗi commit một việc. Tác giả: `LeNhan18 <lnhan8132@gmail.com>`.
