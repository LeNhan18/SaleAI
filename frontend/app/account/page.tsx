"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAccount } from "@/components/AccountProvider";
import { AccountBalanceCard } from "@/components/AccountBalanceCard";
import { clearSearchHistory, deleteAccount, deletePurchase, getPurchases, getSearchHistory, markPurchased, type PurchaseHistoryItem, type SearchHistoryItem } from "@/lib/account";
import { formatVnd, IS_MOCK_MODE, type ShoppingIntent } from "@/lib/api";
import { readVndInput } from "@/lib/accountForms";
import { CATEGORY_LABELS, COLOR_LABELS } from "@/lib/labels";
import { authenticate, getSessionSnapshot } from "@/lib/session";

const inputClass = "min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-3 text-base disabled:opacity-60";
const actionClass = "inline-flex min-h-[44px] items-center justify-center rounded-xl border border-teal-300 px-3 text-sm font-bold text-teal-800 disabled:opacity-50";
function message(error: unknown): string { return error instanceof Error ? error.message : "Chưa thực hiện được. Bạn thử lại nhé."; }
function intentLabel(intent: ShoppingIntent): string {
  return [intent.category ? CATEGORY_LABELS[intent.category] : "Món đồ chưa xác định", intent.color ? COLOR_LABELS[intent.color] : null].filter(Boolean).join(" · ");
}
function timeLabel(value: string): string { const date = new Date(value); return Number.isNaN(date.valueOf()) ? "Chưa xác minh thời điểm" : date.toLocaleString("vi-VN"); }

function LoginForm() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError(null);
    const normalized = username.trim().toLowerCase();
    if (!/^[a-z0-9_.-]{3,32}$/.test(normalized)) { setError("Tên đăng nhập dài 3–32 ký tự, chỉ dùng chữ ASCII, số, dấu chấm, gạch dưới hoặc gạch ngang."); return; }
    const length = Array.from(password).length;
    if (length < 15 || length > 128 || new TextEncoder().encode(password).length > 512) { setError("Mật khẩu cần từ 15 đến 128 ký tự, tối đa 512 byte UTF-8."); return; }
    setBusy(true);
    try { await authenticate(mode, normalized, password); }
    catch (failure) { setError(message(failure)); }
    finally { setPassword(""); setBusy(false); }
  }
  return <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
    <div className="mb-4 flex gap-2">{(["login", "register"] as const).map((item) => <button key={item} type="button" disabled={busy} aria-pressed={mode === item}
      onClick={() => { setMode(item); setError(null); setPassword(""); }} className={`${actionClass} ${mode === item ? "bg-teal-50" : ""}`}>{item === "login" ? "Đăng nhập" : "Đăng ký"}</button>)}</div>
    <form onSubmit={(event) => void submit(event)} className="space-y-3">
      <div><label className="mb-1 block text-sm font-bold" htmlFor="account-username">Tên đăng nhập</label><input id="account-username" autoComplete="username" autoCapitalize="none" spellCheck={false} required minLength={3} maxLength={32} disabled={busy} value={username} onChange={(event) => setUsername(event.target.value)} className={inputClass} /></div>
      <div><label className="mb-1 block text-sm font-bold" htmlFor="account-password">Mật khẩu</label><input id="account-password" type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} required minLength={15} maxLength={256} disabled={busy} value={password} onChange={(event) => setPassword(event.target.value)} className={inputClass} />
      <p className="mt-1 text-xs text-slate-600">15–128 ký tự. Không yêu cầu email.</p></div>
      {error ? <p role="alert" className="text-sm text-rose-800">{error}</p> : null}
      <button disabled={busy} className="min-h-[44px] w-full rounded-xl bg-teal-700 px-4 font-bold text-white disabled:opacity-50">{busy ? "Đang xử lý…" : mode === "login" ? "Đăng nhập tài khoản" : "Tạo tài khoản"}</button>
    </form>
    <p className="mt-3 text-sm text-slate-600">Đăng nhập để lưu hồ sơ và lịch sử riêng. Bạn vẫn có thể <Link href="/" className="font-bold text-teal-800 underline">mua sắm với tư cách khách</Link>.</p>
  </section>;
}

function PurchaseCard({ item, busy, onReplay, onMark, onDelete }: {
  item: PurchaseHistoryItem; busy: boolean; onReplay: (intent: ShoppingIntent) => void;
  onMark: (id: string, amount: number | null) => Promise<void>; onDelete: (id: string) => Promise<unknown>;
}) {
  const [editing, setEditing] = useState(false);
  const [amount, setAmount] = useState(item.paid_vnd === null ? "" : String(item.paid_vnd));
  const [error, setError] = useState<string | null>(null);
  return <li className="space-y-2 rounded-xl border border-slate-200 p-3">
    <p className="font-bold">{intentLabel(item.intent)}</p>
    <p className="text-sm text-slate-700">{item.state === "prepared" ? "Đã chuẩn bị phiếu — chưa xác nhận mua" : "Đã mua — do bạn tự xác nhận"}</p>
    <p className="break-all text-xs text-slate-600">Shop: {item.shop_id} · Mã: {item.offer_id}{item.selected_size ? ` · Size ${item.selected_size}` : ""}</p>
    <p className="text-xs text-slate-600">{timeLabel(item.created_at)}</p>
    {item.paid_vnd !== null ? <p className="text-sm">Đã trả (tự khai): <strong>{formatVnd(item.paid_vnd)}</strong></p> : null}
    <div className="flex flex-wrap gap-2"><button type="button" disabled={busy} onClick={() => onReplay(item.intent)} className={actionClass}>Tìm lại giá hiện tại</button>
      <button type="button" disabled={busy} onClick={() => setEditing((value) => !value)} className={actionClass}>{item.state === "prepared" ? "Tôi xác nhận đã mua" : "Sửa số tiền tự khai"}</button>
      <button type="button" disabled={busy} onClick={() => void onDelete(item.id)} className="min-h-[44px] px-2 text-sm font-bold text-rose-800">Xóa bản ghi</button></div>
    {editing ? <form className="space-y-2 border-t border-slate-200 pt-3" onSubmit={(event) => { event.preventDefault(); setError(null); try { const value = readVndInput(amount, true); void onMark(item.id, value).then(() => setEditing(false)).catch((failure) => setError(message(failure))); } catch (failure) { setError(message(failure)); } }}>
      <p className="text-sm text-amber-950">Chỉ ghi nhận lời xác nhận của bạn; không xác minh thanh toán và không trừ số dư.</p>
      <label className="block text-sm" htmlFor={`paid-${item.id}`}>Số tiền đã trả (VND, không bắt buộc)</label><input id={`paid-${item.id}`} inputMode="numeric" autoComplete="off" value={amount} onChange={(event) => setAmount(event.target.value)} disabled={busy} className={inputClass} />
      <button disabled={busy} className={actionClass}>Lưu xác nhận tự khai</button>{error ? <p role="alert" className="text-sm text-rose-800">{error}</p> : null}
    </form> : null}
  </li>;
}

function Dashboard() {
  const account = useAccount();
  const router = useRouter();
  const [searches, setSearches] = useState<SearchHistoryItem[]>([]);
  const [purchases, setPurchases] = useState<PurchaseHistoryItem[]>([]);
  const [searchCursor, setSearchCursor] = useState<string | null>(null);
  const [purchaseCursor, setPurchaseCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const alive = useRef(true);
  const valid = useCallback(() => alive.current && account.epoch === getSessionSnapshot().epoch, [account.epoch]);
  const load = useCallback(async () => {
    setLoading(true); setError(null);
    const results = await Promise.allSettled([getSearchHistory(), getPurchases()]);
    if (!valid()) return;
    if (results[0].status === "fulfilled") { setSearches(results[0].value.items); setSearchCursor(results[0].value.next_cursor); }
    if (results[1].status === "fulfilled") { setPurchases(results[1].value.items); setPurchaseCursor(results[1].value.next_cursor); }
    if (results.some((result) => result.status === "rejected")) setError("Chưa tải đủ lịch sử. Bạn thử tải lại nhé.");
    setLoading(false);
  }, [valid]);
  useEffect(() => { alive.current = true; void load(); return () => { alive.current = false; }; }, [load]);
  async function action(task: () => Promise<void>) {
    setBusy(true); setError(null);
    try { await task(); return true; } catch (failure) { if (valid()) setError(message(failure)); return false; }
    finally { if (valid()) setBusy(false); }
  }
  function replay(intent: ShoppingIntent) { account.replaySearch(intent); router.push("/"); }
  async function mark(id: string, amount: number | null) {
    const saved = await action(async () => { const updated = await markPurchased(id, amount); if (valid()) setPurchases((items) => items.map((item) => item.id === id ? updated : item)); });
    if (!saved) throw new Error("Chưa lưu được xác nhận. Bạn thử lại nhé.");
  }
  const blocked = busy || loading;
  return <div className="space-y-4">
    <section className="rounded-2xl border border-teal-200 bg-teal-50 p-4"><h2 className="break-all font-extrabold">Xin chào, {account.user?.username}</h2><p className="mt-1 text-sm">Hồ sơ và lịch sử được lưu riêng cho tài khoản này.</p><Link href="/profile" className={`${actionClass} mt-3 bg-white`}>Sửa số đo, chiều cao và cân nặng</Link></section>
    <AccountBalanceCard />
    {error ? <p role="alert" className="rounded-xl bg-rose-50 p-3 text-sm text-rose-800">{error}</p> : null}
    <section aria-labelledby="search-history-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4"><h2 id="search-history-heading" className="font-extrabold">Lịch sử tìm kiếm</h2>
      <p className="text-sm text-slate-600">Chỉ lưu điều kiện tìm, không lưu câu nói. Tìm lại sẽ kiểm tra giá và dữ kiện hiện tại.</p>
      {loading ? <p role="status">Đang tải lịch sử…</p> : searches.length === 0 ? <p className="text-sm text-slate-600">Chưa có lượt tìm kiếm đã lưu.</p> : <ul className="space-y-2">{searches.map((item) => <li key={item.id} className="rounded-xl border border-slate-200 p-3"><p className="font-bold">{intentLabel(item.intent)}</p>{item.intent.budget_max_vnd !== null ? <p className="text-sm">Ngân sách đã đặt: {formatVnd(item.intent.budget_max_vnd)}</p> : null}<p className="mt-1 text-xs text-slate-600">{timeLabel(item.created_at)}</p><button type="button" disabled={blocked} className={`${actionClass} mt-2`} onClick={() => replay(item.intent)}>Tìm lại với điều kiện này</button></li>)}</ul>}
      {searchCursor ? <button type="button" disabled={blocked} className={actionClass} onClick={() => void action(async () => { const page = await getSearchHistory(searchCursor); if (valid()) { setSearches((items) => [...items, ...page.items]); setSearchCursor(page.next_cursor); } })}>Xem thêm tìm kiếm</button> : null}
      {searches.length > 0 ? <><button type="button" disabled={blocked} className="min-h-[44px] text-sm font-bold text-rose-800" onClick={() => setConfirmClear((value) => !value)}>Xóa lịch sử tìm kiếm</button>{confirmClear ? <div className="rounded-xl bg-rose-50 p-3"><p className="text-sm">Xóa toàn bộ lịch sử tìm kiếm của tài khoản?</p><button type="button" disabled={blocked} className="min-h-[44px] font-bold text-rose-800" onClick={() => void action(async () => { await clearSearchHistory(); if (valid()) { setSearches([]); setSearchCursor(null); setConfirmClear(false); } })}>Xác nhận xóa lịch sử</button></div> : null}</> : null}
      <button type="button" disabled={busy || loading} className={actionClass} onClick={() => void load()}>Tải lại lịch sử</button>
    </section>
    <section aria-labelledby="purchase-history-heading" className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4"><h2 id="purchase-history-heading" className="font-extrabold">Lịch sử chuẩn bị mua và tự xác nhận</h2><p className="text-sm text-slate-600">Phiếu đơn và MoMo mô phỏng không phải đơn đã thanh toán. Tên, ảnh và giá cũ không được lưu; thiếu dữ kiện hiện tại vẫn là chưa xác minh.</p>
      {!loading && purchases.length === 0 ? <p className="text-sm text-slate-600">Chưa có bản ghi mua sắm.</p> : null}
      <ul className="space-y-3">{purchases.map((item) => <PurchaseCard key={item.id} item={item} busy={blocked} onReplay={replay} onMark={mark} onDelete={(id) => action(async () => { await deletePurchase(id); if (valid()) setPurchases((items) => items.filter((entry) => entry.id !== id)); })} />)}</ul>
      {purchaseCursor ? <button type="button" disabled={blocked} className={actionClass} onClick={() => void action(async () => { const page = await getPurchases(purchaseCursor); if (valid()) { setPurchases((items) => [...items, ...page.items]); setPurchaseCursor(page.next_cursor); } })}>Xem thêm bản ghi mua</button> : null}
    </section>
    <section className="rounded-2xl border border-rose-200 bg-white p-4"><button type="button" disabled={blocked} onClick={() => setDeleteOpen((value) => !value)} className="min-h-[44px] text-sm font-bold text-rose-800">Xóa tài khoản và dữ liệu</button>
      {deleteOpen ? <form className="mt-2 space-y-3" onSubmit={(event) => { event.preventDefault(); void action(async () => { try { await deleteAccount(deletePassword); } finally { setDeletePassword(""); } }); }}><p className="text-sm text-rose-900">Thao tác này xóa tài khoản, hồ sơ, số dư tự khai và lịch sử trên SaleAI. Không hủy giao dịch tại shop. Nhập lại mật khẩu để xác nhận.</p><label htmlFor="delete-account-password" className="block text-sm font-bold">Mật khẩu xác nhận xóa</label><input id="delete-account-password" type="password" autoComplete="current-password" minLength={15} maxLength={256} required value={deletePassword} onChange={(event) => setDeletePassword(event.target.value)} disabled={blocked} className={inputClass} /><button disabled={blocked} className="min-h-[44px] rounded-xl bg-rose-700 px-4 font-bold text-white">Xác nhận xóa vĩnh viễn</button></form> : null}
    </section>
  </div>;
}

export default function AccountPage() {
  const { user } = useAccount();
  return <div className="space-y-4 pb-8"><h1 className="text-xl font-extrabold">Tài khoản SaleAI</h1>{IS_MOCK_MODE ? <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950">Tài khoản thử chỉ tồn tại trong bộ nhớ trang; tải lại sẽ xóa dữ liệu thử. Không dùng mật khẩu thật.</p> : null}{user ? <Dashboard /> : <LoginForm />}</div>;
}
