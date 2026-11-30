// PostToolUse(Edit|Write): cảnh báo print/console.log và nhắc kiểm tra theo miền. Không chặn, luôn exit 0.
const fs = require("fs");
let raw = "";
process.stdin.on("data", (c) => (raw += c));
process.stdin.on("end", () => {
  const notes = [];
  try {
    const ti = JSON.parse(raw || "{}").tool_input || {};
    const fp = String(ti.file_path || ti.path || "").replace(/\\/g, "/");
    if (!fp) process.exit(0);
    let text = "";
    try { text = fs.readFileSync(fp, "utf8"); } catch (_) {}
    if (/\/backend\/saleai\/.*\.py$/.test(fp) && /^\s*print\(/m.test(text)) notes.push("Có print() trong backend/saleai — dùng logging, không log transcript/số đo.");
    if (/\/frontend\/(app|components|lib)\/.*\.(ts|tsx)$/.test(fp) && /console\.log\(/.test(text)) notes.push("Có console.log trong frontend — xoá trước khi commit.");
    if (/\/backend\/saleai\/core\//.test(fp)) notes.push("Đã sửa core: thêm/cập nhật test trong backend/tests/core/ và chạy `cd backend && python -m pytest -q tests/core`.");
    if (/\/backend\/saleai\/prompts\//.test(fp)) notes.push("Đã sửa prompt: tăng số phiên bản ở dòng đầu và chạy /eval.");
    if (/\/data\/catalog\//.test(fp)) notes.push("Đã sửa catalog: giữ đủ ca demo trong docs/product.md, shop có '(HƯ CẤU)', link example.com/saleai-demo; chạy test adapter.");
    if (/\/backend\/saleai\/schemas\/|\/frontend\/lib\/api\.ts$/.test(fp)) notes.push("Đã đổi schema/kiểu API: giữ khớp docs/api-contract.md ở cả hai phía.");
    if (notes.length) {
      process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: notes.join("\n") } }));
    }
  } catch (_) {}
  process.exit(0);
});
