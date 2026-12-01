"use client";

import { useState } from "react";
import {
  ApiError,
  formatVnd,
  getAnonId,
  prepareOrder,
  type CheckResult,
  type OrderPrepareResponse,
  type Profile,
  type ShoppingIntent,
} from "@/lib/api";
import { formatEtaRange } from "@/lib/labels";
import { ErrorState } from "./ErrorState";

export type OrderPrepareProps = {
  offerId: string;
  size: string | null;
  intent: ShoppingIntent;
  tempProfile: Profile | null;
  onDone: () => void;
};

type Stage = "idle" | "preparing" | "slip" | "confirmed";

function isHttpUrl(url: string): boolean {
  return url.startsWith("https://") || url.startsWith("http://");
}

function CheckLine({ check }: { check: CheckResult }) {
  const mark = check.status === "pass" ? "✓" : check.status === "fail" ? "✗" : "?";
  const tone =
    check.status === "pass"
      ? "text-emerald-800"
      : check.status === "fail"
        ? "text-rose-800"
        : "text-amber-900";
  return (
    <li className={`flex items-start gap-2 text-sm ${tone}`}>
      <span aria-hidden="true" className="font-bold">
        {mark}
      </span>
      <span className="leading-snug">{check.message}</span>
    </li>
  );
}

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1 text-sm">
      <dt className="text-slate-600">{label}</dt>
      <dd className={strong ? "text-lg font-extrabold text-teal-700" : "text-right font-semibold text-slate-900"}>
        {value}
      </dd>
    </div>
  );
}

function OpenLink({ url, label, primary }: { url: string; label: string; primary?: boolean }) {
  if (!isHttpUrl(url)) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex min-h-[48px] w-full items-center justify-center rounded-xl px-4 py-3 text-base font-bold transition ${
        primary
          ? "bg-teal-700 text-white shadow-sm hover:bg-teal-800"
          : "border border-teal-300 bg-white text-teal-800 hover:bg-teal-50"
      }`}
    >
      {label} ↗
    </a>
  );
}

export function OrderPrepare({ offerId, size, intent, tempProfile, onDone }: OrderPrepareProps) {
  const [stage, setStage] = useState<Stage>("idle");
  const [data, setData] = useState<OrderPrepareResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handlePrepare() {
    setStage("preparing");
    setError(null);
    try {
      const res = await prepareOrder(
        offerId,
        intent,
        getAnonId(),
        size,
        intent.profile_mode === "temp" ? tempProfile : null,
      );
      setData(res);
      setStage("slip");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chưa chuẩn bị được đơn lúc này. Bạn thử lại nhé.");
      setStage("idle");
    }
  }

  if (error) {
    return <ErrorState message={error} onRetry={() => void handlePrepare()} />;
  }

  if (stage === "idle" || stage === "preparing") {
    return (
      <button
        type="button"
        onClick={() => void handlePrepare()}
        disabled={stage === "preparing"}
        className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:opacity-60"
      >
        {stage === "preparing" ? "Đang chuẩn bị đơn…" : "Chuẩn bị đơn"}
      </button>
    );
  }

  if (!data) return null;
  const { order } = data;

  if (stage === "confirmed") {
    return (
      <div className="space-y-3 rounded-2xl border-2 border-amber-400 bg-amber-50 p-4 text-amber-950">
        <p className="text-lg font-extrabold leading-snug">Mô phỏng — không trừ tiền, không kết nối ví MoMo</p>
        <p className="text-sm leading-relaxed">
          Đây chỉ là bước thử trong bản demo. Để mua thật, bạn mở trang của shop và thanh toán tại đó.
          {order.total_vnd !== null ? ` Tổng đến tay dự kiến: ${formatVnd(order.total_vnd)}.` : ""}
        </p>
        <OpenLink url={order.open_url} label="Mở trang mua" primary />
        <button
          type="button"
          onClick={onDone}
          className="min-h-[48px] w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-base font-semibold text-slate-800 hover:bg-slate-50"
        >
          Xong
        </button>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
      <h3 className="text-base font-extrabold text-slate-900">Phiếu đơn</h3>
      <dl className="divide-y divide-slate-200">
        <Row label="Món" value={order.title} />
        <Row label="Shop" value={order.shop_name} />
        <Row label="Màu" value={order.color_label} />
        {order.size ? <Row label="Size" value={order.size} /> : null}
        <Row label="Giá" value={formatVnd(order.price_vnd)} />
        <Row
          label="Phí ship"
          value={order.shipping_fee_vnd !== null ? formatVnd(order.shipping_fee_vnd) : "Chưa rõ"}
        />
        {order.verified_discount_vnd > 0 ? (
          <Row label="Giảm giá" value={`− ${formatVnd(order.verified_discount_vnd)}`} />
        ) : null}
        {order.momo_voucher_vnd > 0 ? (
          <Row label="Voucher MoMo" value={`− ${formatVnd(order.momo_voucher_vnd)}`} />
        ) : null}
        <Row
          label="Tổng tiền đến tay"
          value={order.total_vnd !== null ? formatVnd(order.total_vnd) : "Chưa rõ"}
          strong
        />
        <Row label="Ngày giao" value={formatEtaRange(order.eta_from, order.eta_to)} />
        <Row label="Đổi trả" value={order.return_days !== null ? `${order.return_days} ngày` : "Chưa rõ"} />
      </dl>

      {data.checks.length > 0 ? (
        <ul className="space-y-1.5 border-t border-slate-200 pt-3">
          {data.checks.map((c) => (
            <CheckLine key={`${c.name}-${c.reason}`} check={c} />
          ))}
        </ul>
      ) : null}

      {data.can_pay ? (
        <button
          type="button"
          onClick={() => setStage("confirmed")}
          className="min-h-[48px] w-full rounded-xl bg-pink-600 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-pink-700 active:bg-pink-800"
        >
          Thanh toán bằng MoMo (mô phỏng)
        </button>
      ) : (
        <>
          {data.note ? (
            <p role="note" className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-950">
              {data.note}
            </p>
          ) : null}
          <OpenLink url={order.open_url} label="Mở trang shop" primary />
        </>
      )}
    </div>
  );
}
