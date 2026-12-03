import type { Profile, ShoppingIntent } from "./api";
import type { AccountBalance, PurchaseHistoryItem, SearchHistoryItem } from "./account";
import { getSessionSnapshot } from "./session";

export type MockAccount = {
  profile: Omit<Profile, "anon_id">;
  balance: AccountBalance;
  searches: SearchHistoryItem[];
  purchases: PurchaseHistoryItem[];
  keys: Map<string, string>;
};
const accounts = new Map<string, MockAccount>();
export function blankAccountProfile(): Omit<Profile, "anon_id"> {
  return { measurements: { chest_cm: null, waist_cm: null, shoulder_cm: null, height_cm: null, weight_kg: null }, fit_pref: null, region: null, default_budget_vnd: null, updated_at: null };
}
export function mockAccount(): MockAccount {
  const user = getSessionSnapshot().user;
  if (!user) throw new Error("Bạn cần đăng nhập.");
  let data = accounts.get(user.id);
  if (!data) {
    data = { profile: blankAccountProfile(), balance: { balance_vnd: null, currency: "VND", source: "self_reported", updated_at: null }, searches: [], purchases: [], keys: new Map() };
    accounts.set(user.id, data);
  }
  return data;
}
export function deleteMockAccount() {
  const user = getSessionSnapshot().user;
  if (user) accounts.delete(user.id);
}
function alreadyRecorded(data: MockAccount, key: string, payload: object): boolean {
  const signature = JSON.stringify(payload);
  const existing = data.keys.get(key);
  if (existing !== undefined && existing !== signature) throw new Error("Mã thao tác đã dùng cho nội dung khác.");
  data.keys.set(key, signature);
  return existing !== undefined;
}
export function recordMockSearch(intent: ShoppingIntent, key: string) {
  if (!getSessionSnapshot().user) return;
  const data = mockAccount();
  if (alreadyRecorded(data, `search:${key}`, { intent })) return;
  data.searches.unshift({ id: crypto.randomUUID(), created_at: new Date().toISOString(), intent: structuredClone(intent) });
  data.searches = data.searches.slice(0, 200);
}
export function recordMockPrepare(offerId: string, intent: ShoppingIntent, size: string | null, key: string) {
  if (!getSessionSnapshot().user) return;
  const data = mockAccount();
  if (alreadyRecorded(data, `prepare:${key}`, { offerId, intent, size })) return;
  const now = new Date().toISOString();
  data.purchases.unshift({ id: crypto.randomUUID(), created_at: now, updated_at: now, offer_id: offerId, shop_id: "mock", source: "mock", selected_size: size, state: "prepared", intent: structuredClone(intent), paid_vnd: null });
  data.purchases = data.purchases.slice(0, 200);
}
