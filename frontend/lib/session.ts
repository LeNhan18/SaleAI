export type AccountUser = { id: string; username: string; created_at: string };
export type SessionView = { user: AccountUser | null; csrf_token: string | null };
export type SessionSnapshot = SessionView & {
  status: "loading" | "ready" | "error";
  epoch: number;
  error: string | null;
};

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const MOCK = process.env.NEXT_PUBLIC_USE_MOCKS === "1";
const INITIAL: SessionSnapshot = { user: null, csrf_token: null, status: "loading", epoch: 0, error: null };
let snapshot = INITIAL;
let generation = 0;
let pending: Promise<SessionView> | null = null;
const listeners = new Set<() => void>();
const changeListeners = new Set<() => void>();
let authBusy = false;
let loggingOut = false;
let rawAuthPending: Promise<SessionView> | null = null;
export const isAuthChanging = () => authBusy || loggingOut;
export function subscribeAuthChanges(listener: () => void): () => void {
  changeListeners.add(listener);
  return () => changeListeners.delete(listener);
}
function announceAuthChange() { changeListeners.forEach((listener) => listener()); }
// Chỉ dùng khi dựng mock; không ghi credential hoặc session ra storage.
const mockUsers = new Map<string, { password: string; user: AccountUser }>();
let mockUser: AccountUser | null = null;

export function sessionAbort(): DOMException {
  return new DOMException("Phiên người dùng đã thay đổi.", "AbortError");
}
export const getSessionSnapshot = () => snapshot;
export const getServerSessionSnapshot = () => INITIAL;
export function subscribeSession(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
function publish(view: SessionView, status: SessionSnapshot["status"] = "ready", error: string | null = null, boundary = false) {
  const changed = snapshot.user?.id !== view.user?.id;
  snapshot = { ...view, status, error, epoch: snapshot.epoch + (changed || boundary ? 1 : 0) };
  listeners.forEach((listener) => listener());
}
export function invalidateSession(message = "Phiên đăng nhập đã hết hạn. Bạn đăng nhập lại để dùng dữ liệu tài khoản.") {
  generation += 1;
  pending = null;
  publish({ user: null, csrf_token: null }, "ready", message, true);
}
async function sessionFetch(path: string, body?: object, csrf?: string | null): Promise<SessionView> {
  const controller = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const deadline = new Promise<never>((_, reject) => {
    timer = setTimeout(() => {
      controller.abort();
      reject(new Error("Máy chủ phản hồi quá lâu. Bạn kiểm tra kết nối rồi thử lại nhé."));
    }, 15_000);
  });
  const work = async (): Promise<SessionView> => {
  const headers = new Headers();
  if (body !== undefined || path === "/auth/logout") {
    headers.set("Content-Type", "application/json");
    headers.set("X-SaleAI-Client", "web");
  }
  if (csrf) headers.set("X-CSRF-Token", csrf);
  const response = await fetch(`${BASE}${path}`, {
    method: body !== undefined || path === "/auth/logout" ? "POST" : "GET",
    credentials: "include", cache: "no-store", headers, signal: controller.signal,
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
  if (!response.ok) {
    let message = response.status === 429 ? "Bạn thao tác hơi nhanh. Vui lòng thử lại sau." : "Chưa thực hiện được. Bạn kiểm tra thông tin rồi thử lại.";
    const detail: unknown = await response.json().catch(() => null);
    if (detail && typeof detail === "object" && "detail" in detail && typeof detail.detail === "string") message = detail.detail;
    throw new Error(message);
  }
  return await response.json() as SessionView;
  };
  try { return await Promise.race([work(), deadline]); }
  finally { if (timer !== undefined) clearTimeout(timer); }
}
export function getSession(force = false): Promise<SessionView> {
  if (pending) return pending;
  if (!force && snapshot.status === "ready") return Promise.resolve({ user: snapshot.user, csrf_token: snapshot.csrf_token });
  const load = ++generation;
  const promise = Promise.resolve().then(async () => {
    try {
      const view = MOCK ? { user: mockUser, csrf_token: mockUser ? "mock-csrf" : null } : await sessionFetch("/auth/me");
      if (load !== generation) throw sessionAbort();
      publish(view);
      return view;
    } catch (error) {
      if (load === generation) publish({ user: null, csrf_token: null }, "error", "Không kiểm tra được phiên đăng nhập. Hãy thử kết nối lại.", true);
      throw error;
    } finally {
      if (load === generation) pending = null;
    }
  });
  pending = promise;
  return promise;
}
export async function authenticate(mode: "login" | "register", username: string, password: string): Promise<SessionView> {
  if (isAuthChanging()) throw new Error("Đang đổi phiên đăng nhập. Bạn chờ một chút nhé.");
  authBusy = true;
  try {
  const operation = ++generation;
  const epoch = snapshot.epoch;
  pending = null;
  let view: SessionView;
  if (MOCK) {
    const normalized = username.trim().toLowerCase();
    const length = Array.from(password).length;
    if (!/^[a-z0-9_.-]{3,32}$/.test(normalized) || length < 15 || length > 128 || new TextEncoder().encode(password).length > 512) throw new Error("Tên đăng nhập hoặc mật khẩu chưa hợp lệ.");
    const existing = mockUsers.get(normalized);
    if (mode === "register" && existing) throw new Error("Tên đăng nhập đã được sử dụng.");
    if (mode === "login" && (!existing || existing.password !== password)) throw new Error("Tên đăng nhập hoặc mật khẩu không đúng.");
    const record = existing ?? { password, user: { id: crypto.randomUUID(), username: normalized, created_at: new Date().toISOString() } };
    mockUsers.set(normalized, record);
    view = { user: record.user, csrf_token: "mock-csrf" };
  } else {
    rawAuthPending = sessionFetch(`/auth/${mode}`, { username, password });
    view = await rawAuthPending;
  }
  if (operation !== generation || epoch !== snapshot.epoch) {
    // Một response auth muộn vẫn có thể đổi HttpOnly cookie. Đồng bộ lại sau
    // response đó, trừ khi logout đang chờ chính response này để thu hồi cookie.
    if (!loggingOut) { announceAuthChange(); await refreshPeerSession(); }
    throw sessionAbort();
  }
  mockUser = MOCK ? view.user : null;
  publish(view);
  announceAuthChange();
  return view;
  } finally { authBusy = false; rawAuthPending = null; }
}
export async function logout(): Promise<void> {
  if (loggingOut) throw new Error("Đang đăng xuất.");
  loggingOut = true;
  let csrf = snapshot.csrf_token;
  const earlierAuth = rawAuthPending;
  const operation = ++generation;
  pending = null;
  // Hủy giao diện/mic cũ ngay trước khi chờ mạng.
  publish({ user: null, csrf_token: null }, "loading", null, true);
  try {
    if (earlierAuth) csrf = (await earlierAuth.catch(() => null))?.csrf_token ?? csrf;
    if (!MOCK) await sessionFetch("/auth/logout", undefined, csrf);
    if (operation !== generation) throw sessionAbort();
    mockUser = null;
    publish({ user: null, csrf_token: null });
    announceAuthChange();
  } catch (error) {
    if (operation === generation) publish({ user: null, csrf_token: null }, "error", "Chưa đăng xuất được. Hãy kiểm tra lại kết nối.");
    throw error;
  } finally { loggingOut = false; }
}
export function forgetDeletedAccount() {
  if (MOCK && mockUser) mockUsers.delete(mockUser.username);
  mockUser = null;
  invalidateSession("Đã xóa tài khoản và dữ liệu của bạn.");
  announceAuthChange();
}
export function verifyMockPassword(password: string): void {
  if (!MOCK || !mockUser || mockUsers.get(mockUser.username)?.password !== password) throw new Error("Mật khẩu xác nhận không đúng.");
}
export function refreshPeerSession(): Promise<SessionView> {
  if (loggingOut) return Promise.resolve({ user: null, csrf_token: null });
  generation += 1;
  pending = null;
  publish({ user: null, csrf_token: null }, "loading", null, true);
  return getSession(true);
}
