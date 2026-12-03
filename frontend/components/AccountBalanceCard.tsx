"use client";

import { useEffect, useRef, useState } from "react";
import { getBalance, saveBalance, type AccountBalance } from "@/lib/account";
import { formatVnd } from "@/lib/api";
import { readVndInput } from "@/lib/accountForms";
import { getSessionSnapshot } from "@/lib/session";
import { useAccount } from "./AccountProvider";

export function AccountBalanceCard() {
  const { epoch } = useAccount();
  const [data, setData] = useState<AccountBalance | null>(null);
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    void getBalance().then((balance) => {
      if (!alive.current || epoch !== getSessionSnapshot().epoch) return;
      setData(balance); setAmount(balance.balance_vnd === null ? "" : String(balance.balance_vnd));
    }).catch(() => { if (alive.current) setError("Chưa tải được số dư. Bạn có thể thử lưu lại sau."); });
    return () => { alive.current = false; };
  }, [epoch]);
  async function save(event: React.FormEvent) {
    event.preventDefault(); setError(null); setNotice(null);
    try {
      const value = readVndInput(amount);
      if (value === null) return;
      setBusy(true);
      const balance = await saveBalance(value);
      if (!alive.current || epoch !== getSessionSnapshot().epoch) return;
      setData(balance); setNotice("Đã lưu số dư tự khai báo. Không có giao dịch hay trừ tiền.");
    } catch (failure) { if (alive.current) setError(failure instanceof Error ? failure.message : "Chưa lưu được số dư."); }
    finally { if (alive.current) setBusy(false); }
  }
  return <section aria-labelledby="balance-heading" className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
    <h2 id="balance-heading" className="font-extrabold">Số dư tự khai báo</h2>
    <p className="mt-1 text-sm text-slate-600">Bạn tự nhập để tham khảo. Chưa kết nối ví hoặc ngân hàng; mua hàng không tự trừ số dư này.</p>
    <p className="my-3 text-xl font-extrabold text-teal-800">{data?.balance_vnd != null ? formatVnd(data.balance_vnd) : "Chưa khai báo"}</p>
    <form onSubmit={(event) => void save(event)} className="space-y-2">
      <label htmlFor="account-balance" className="block text-sm font-semibold">Số tiền (VND, chỉ nhập chữ số)</label>
      <div className="flex gap-2"><input id="account-balance" inputMode="numeric" autoComplete="off" required value={amount} disabled={busy}
        onChange={(event) => setAmount(event.target.value)} className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-slate-300 px-3 text-base" />
      <button disabled={busy} className="min-h-[44px] rounded-xl bg-teal-700 px-4 font-bold text-white disabled:opacity-50">{busy ? "Đang lưu…" : "Lưu số dư"}</button></div>
    </form>
    {error ? <p role="alert" className="mt-2 text-sm text-rose-800">{error}</p> : null}
    {notice ? <p role="status" className="mt-2 text-sm text-teal-800">{notice}</p> : null}
  </section>;
}
