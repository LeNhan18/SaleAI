import { IS_MOCK_MODE, request, type Profile, type ShoppingIntent } from "./api";
import { blankAccountProfile, deleteMockAccount, mockAccount } from "./accountMock";
import { forgetDeletedAccount, getSession, getSessionSnapshot, sessionAbort, verifyMockPassword } from "./session";

export type AccountProfile = Omit<Profile, "anon_id">;
export type AccountBalance = { balance_vnd: number | null; currency: "VND"; source: "self_reported"; updated_at: string | null };
export type SearchHistoryItem = { id: string; created_at: string; intent: ShoppingIntent };
export type PurchaseHistoryItem = {
  id: string; created_at: string; updated_at: string; offer_id: string; shop_id: string; source: string;
  selected_size: string | null; state: "prepared" | "self_reported_purchased"; intent: ShoppingIntent; paid_vnd: number | null;
};
export type HistoryPage<T> = { items: T[]; next_cursor: string | null };
const body = (method: string, value?: object): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, ...(value ? { body: JSON.stringify(value) } : {}) });
async function requireAccount() {
  const started = getSessionSnapshot();
  const session = await getSession();
  if ((started.status === "ready" && started.epoch !== getSessionSnapshot().epoch) || session.user?.id !== getSessionSnapshot().user?.id) throw sessionAbort();
  if (!session.user) throw new Error("Bạn cần đăng nhập để sử dụng dữ liệu tài khoản.");
  return getSessionSnapshot().epoch;
}
export async function getAccountProfile(): Promise<AccountProfile> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  return IS_MOCK_MODE ? structuredClone(mockAccount().profile) : request<AccountProfile>("/account/profile");
}
export async function saveAccountProfile(profile: AccountProfile): Promise<AccountProfile> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  const { measurements, fit_pref, region, default_budget_vnd } = profile;
  const editable = { measurements, fit_pref, region, default_budget_vnd };
  if (IS_MOCK_MODE) return structuredClone(mockAccount().profile = { ...editable, updated_at: new Date().toISOString() });
  return request<AccountProfile>("/account/profile", body("PUT", editable));
}
export async function deleteAccountProfile(): Promise<void> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) mockAccount().profile = blankAccountProfile();
  else await request("/account/profile", body("DELETE"));
}
export async function getBalance(): Promise<AccountBalance> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  return IS_MOCK_MODE ? structuredClone(mockAccount().balance) : request<AccountBalance>("/account/balance");
}
export async function saveBalance(balance_vnd: number): Promise<AccountBalance> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) return structuredClone(mockAccount().balance = { balance_vnd, currency: "VND", source: "self_reported", updated_at: new Date().toISOString() });
  return request<AccountBalance>("/account/balance", body("PUT", { balance_vnd }));
}
export async function getSearchHistory(cursor?: string): Promise<HistoryPage<SearchHistoryItem>> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  return IS_MOCK_MODE ? { items: structuredClone(mockAccount().searches), next_cursor: null } : request(`/account/search-history?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`);
}
export async function clearSearchHistory(): Promise<void> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) mockAccount().searches = [];
  else await request("/account/search-history", body("DELETE"));
}
export async function getPurchases(cursor?: string): Promise<HistoryPage<PurchaseHistoryItem>> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  return IS_MOCK_MODE ? { items: structuredClone(mockAccount().purchases), next_cursor: null } : request(`/account/purchases?limit=20${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`);
}
export async function markPurchased(id: string, paid_vnd: number | null): Promise<PurchaseHistoryItem> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) {
    const item = mockAccount().purchases.find((entry) => entry.id === id);
    if (!item) throw new Error("Không tìm thấy bản ghi.");
    Object.assign(item, { state: "self_reported_purchased", paid_vnd, updated_at: new Date().toISOString() });
    return structuredClone(item);
  }
  return request(`/account/purchases/${encodeURIComponent(id)}`, body("PATCH", { state: "self_reported_purchased", paid_vnd }));
}
export async function deletePurchase(id: string): Promise<void> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) mockAccount().purchases = mockAccount().purchases.filter((item) => item.id !== id);
  else await request(`/account/purchases/${encodeURIComponent(id)}`, body("DELETE"));
}
export async function deleteAccount(password: string): Promise<void> {
  const epoch = await requireAccount();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (IS_MOCK_MODE) { verifyMockPassword(password); deleteMockAccount(); }
  else await request("/account", body("DELETE", { password }));
  forgetDeletedAccount();
}
