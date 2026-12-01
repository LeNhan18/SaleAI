const ANON_STORAGE_KEY = "anon_id";

// Khớp chuẩn RFC 4122 UUID v4 và khớp UUID_PATTERN ở backend (không khoảng trắng thừa).
const UUID_V4_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

let fallbackAnonId = "";

export function isValidUuidV4(value: string): boolean {
  return UUID_V4_RE.test(value);
}

export function generateUuidV4(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    const id = crypto.randomUUID();
    if (isValidUuidV4(id)) {
      return id;
    }
  }
  if (typeof crypto !== "undefined" && typeof crypto.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (ch) => {
    const rand = Math.floor(Math.random() * 16);
    const val = ch === "x" ? rand : (rand & 0x3) | 0x8;
    return val.toString(16);
  });
}

export function peekAnonId(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    const existing = window.localStorage.getItem(ANON_STORAGE_KEY);
    if (existing !== null && isValidUuidV4(existing)) {
      return existing;
    }
    return isValidUuidV4(fallbackAnonId) ? fallbackAnonId : null;
  } catch {
    return isValidUuidV4(fallbackAnonId) ? fallbackAnonId : null;
  }
}

export function getAnonId(): string {
  if (typeof window === "undefined") {
    return "";
  }
  try {
    const existing = window.localStorage.getItem(ANON_STORAGE_KEY);
    if (existing !== null && isValidUuidV4(existing)) {
      return existing;
    }
    const created = generateUuidV4();
    fallbackAnonId = created;
    window.localStorage.setItem(ANON_STORAGE_KEY, created);
    return created;
  } catch {
    if (!isValidUuidV4(fallbackAnonId)) {
      fallbackAnonId = generateUuidV4();
    }
    return fallbackAnonId;
  }
}

export function clearAnonId(): void {
  fallbackAnonId = "";
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.removeItem(ANON_STORAGE_KEY);
  } catch {
    // Bỏ qua nếu trình duyệt chặn truy cập localStorage
  }
}

export function resetAnonId(): string {
  clearAnonId();
  return getAnonId();
}
