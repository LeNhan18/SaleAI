// Chỉ kiểm tra dữ liệu nhập. Số dư/giá trị hiển thị lấy từ response backend.
export function readVndInput(raw: string, optional = false): number | null {
  const text = raw.trim();
  if (!text && optional) return null;
  if (!/^\d+$/.test(text)) throw new Error("Nhập số tiền nguyên bằng đồng, không dùng dấu phân cách.");
  const value = Number(text);
  if (!Number.isSafeInteger(value) || value < 0 || value > 1_000_000_000_000_000) throw new Error("Số tiền phải từ 0 đến 1.000.000.000.000.000 đồng.");
  return value;
}
