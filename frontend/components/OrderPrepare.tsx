"use client";

import { useRef, useState } from "react";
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
  fallbackUrl?: string;
  isRealProduct?: boolean;
  onDone: () => void;
};

type Stage = "idle" | "preparing" | "slip" | "confirmed";

type PrepareError = {
  status: number | null;
  title: string;
  message: string;
};

function isSafeHttpsUrl(url: string): boolean {
  return url.startsWith("https://");
}

function buildPrepareError(err: unknown): PrepareError {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      return {
        status: 429,
        title: "Bạn thao tác hơi nhanh",
        message:
          err.message ||
          "Hệ thống đang giới hạn lượt gọi tạm thời. Bạn đợi vài giây rồi thử lại nhé.",
      };
    }
    if (err.status === 404) {
      return {
        status: 404,
        title: "Không tìm thấy mẫu này",
        message:
          err.message ||
          "Mẫu sản phẩm không còn trên hệ thống. Bạn chọn mẫu khác hoặc mở trực tiếp trang shop nhé.",
      };
    }
    if (err.status === 503) {
      return {
        status: 503,
        title: "Shop tạm thời chưa phản hồi",
        message:
          err.message ||
          "Chưa kiểm tra lại được dữ kiện từ shop lúc này. Bạn thử lại hoặc mở trang shop nhé.",
      };
    }
    return {
      status: err.status,
      title: "Chưa chuẩn bị được đơn lúc này",
      message: err.message || "Chưa chuẩn bị được đơn lúc này. Bạn thử lại nhé.",
    };
  }

  return {
    status: null,
    title: "Chưa chuẩn bị được đơn lúc này",
    message: "Chưa chuẩn bị được đơn lúc này. Bạn thử lại nhé.",
  };
}

function getRecheckStatusBadge(status: OrderPrepareResponse["recheck_status"]): {
  label: string;
  cls: string;
} {
  switch (status) {
    case "unchanged":
      return {
        label: "✓ Đã kiểm tra lại",
        cls: "bg-emerald-50 text-emerald-800 ring-emerald-200",
      };
    case "changed":
      return {
        label: "! Dữ kiện vừa thay đổi",
        cls: "bg-amber-50 text-amber-900 ring-amber-300",
      };
    case "no_longer_fits":
      return {
        label: "✗ Không còn đạt điều kiện",
        cls: "bg-rose-50 text-rose-800 ring-rose-200",
      };
    case "unavailable":
      return {
        label: "? Chưa kiểm tra lại được shop",
        cls: "bg-amber-50 text-amber-900 ring-amber-300",
      };
  }
}

function CheckLine({ check }: { check: CheckResult }) {
  if (check.name === "trust") {
    return (
      <li className="rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950">
        <span className="font-extrabold">⚠ Cần cẩn trọng: </span>
        <span className="leading-snug">{check.message}</span>
      </li>
    );
  }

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

function Row({
  label,
  value,
  strong,
  accent,
}: {
  label: string;
  value: string;
  strong?: boolean;
  accent?: "pink" | "emerald";
}) {
  const valueClass = strong
    ? "text-lg font-extrabold text-teal-700"
    : accent === "pink"
      ? "text-right font-bold text-pink-700"
      : accent === "emerald"
        ? "text-right font-semibold text-emerald-700"
        : "text-right font-semibold text-slate-900";

  return (
    <div className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <dt className="text-slate-600">{label}</dt>
      <dd className={valueClass}>{value}</dd>
    </div>
  );
}

function OpenLink({ url, label, primary }: { url: string; label: string; primary?: boolean }) {
  if (!isSafeHttpsUrl(url)) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex min-h-[48px] w-full items-center justify-center gap-1.5 rounded-xl px-4 py-3 text-base font-bold transition ${
        primary
          ? "bg-teal-700 text-white shadow-sm hover:bg-teal-800 active:bg-teal-900"
          : "border border-teal-300 bg-white text-teal-800 hover:bg-teal-50 active:bg-teal-100"
      }`}
    >
      <span>{label}</span>
      <span aria-hidden="true">↗</span>
    </a>
  );
}

export function OrderPrepare({
  offerId,
  size,
  intent,
  tempProfile,
  fallbackUrl,
  isRealProduct = false,
  onDone,
}: OrderPrepareProps) {
  const [stage, setStage] = useState<Stage>("idle");
  const [data, setData] = useState<OrderPrepareResponse | null>(null);
  const [error, setError] = useState<PrepareError | null>(null);
  const idempotencyKey = useRef<string | null>(null);

  async function handlePrepare() {
    setStage("preparing");
    setError(null);
    try {
      idempotencyKey.current ??= crypto.randomUUID();
      const res = await prepareOrder(
        offerId,
        intent,
        getAnonId(),
        size,
        intent.profile_mode === "temp" ? tempProfile : null,
        undefined,
        idempotencyKey.current,
      );
      setData(res);
      setStage("slip");
    } catch (err) {
      setError(buildPrepareError(err));
      setStage("idle");
    }
  }

  if (error) {
    return (
      <div className="space-y-2.5">
        <ErrorState
          title={error.title}
          message={error.message}
          onRetry={() => void handlePrepare()}
          retryLabel="Thử chuẩn bị lại"
          onBack={error.status === 404 ? onDone : undefined}
          backLabel="Quay lại danh sách"
        />
        {fallbackUrl ? <OpenLink url={fallbackUrl} label="Mở trang shop" /> : null}
      </div>
    );
  }

  if (stage === "idle" || stage === "preparing") {
    return (
      <button
        type="button"
        onClick={() => void handlePrepare()}
        disabled={stage === "preparing"}
        className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:opacity-60"
      >
        {stage === "preparing" ? "Đang chuẩn bị phiếu đơn…" : "Chuẩn bị phiếu đơn"}
      </button>
    );
  }

  if (!data) return null;
  const { order } = data;
  const statusBadge = getRecheckStatusBadge(data.recheck_status);
  const hasFailedCheck =
    data.recheck_status === "no_longer_fits" ||
    data.checks.some((check) => check.status === "fail");

  if (stage === "confirmed") {
    return (
      <div className="space-y-3 rounded-2xl border-2 border-pink-300 bg-pink-50/70 p-4 text-slate-900">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-pink-600 px-2.5 py-0.5 text-xs font-extrabold text-white">
            MoMo (mô phỏng)
          </span>
          <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-bold text-amber-950 ring-1 ring-inset ring-amber-300">
            Mô phỏng — không trừ tiền
          </span>
        </div>

        <p className="text-base font-extrabold leading-snug text-slate-950">
          Đã xác nhận phiếu đơn mô phỏng — không kết nối ví và không trừ tiền
        </p>

        <div className="rounded-xl border border-pink-200 bg-white px-3.5 py-2.5 text-sm">
          <p className="font-bold text-slate-900">{order.title}</p>
          <p className="mt-0.5 text-xs text-slate-600">
            {order.shop_name} · Màu {order.color_label}
            {order.size ? ` · Size ${order.size}` : ""}
          </p>
          {order.total_vnd !== null ? (
            <p className="mt-1.5 text-sm font-extrabold text-teal-700">
              Tổng đến tay dự kiến: {formatVnd(order.total_vnd)}
            </p>
          ) : null}
        </div>

        {data.note ? (
          <p role="note" className="text-xs leading-relaxed text-slate-700">
            {data.note}
          </p>
        ) : null}

        <div className="flex flex-col gap-2">
          <OpenLink url={order.open_url} label="Mở trang shop để mua thật" primary />
          <button
            type="button"
            onClick={onDone}
            className="min-h-[48px] w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-base font-semibold text-slate-800 hover:bg-slate-50"
          >
            Xong
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-2xl border border-slate-200 bg-slate-50 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-base font-extrabold text-slate-900">Phiếu đơn mô phỏng</h3>
          <p className="mt-0.5 text-xs font-semibold text-pink-700">
            {data.simulated ? "Mô phỏng — không trừ tiền" : "Xem lại thông tin trước khi mở shop"}
          </p>
        </div>
        <span
          className={`inline-flex rounded-full px-2.5 py-1 text-xs font-bold ring-1 ring-inset ${statusBadge.cls}`}
        >
          {statusBadge.label}
        </span>
      </div>

      <dl className="divide-y divide-slate-200 rounded-xl border border-slate-200/80 bg-white px-3.5 py-1">
        <Row label="Sản phẩm" value={order.title} />
        <Row label="Shop" value={order.shop_name} />
        <Row label="Màu" value={order.color_label} />
        {order.size ? <Row label="Size" value={order.size} /> : null}
        <Row label="Giá sản phẩm" value={formatVnd(order.price_vnd)} />
        <Row
          label="Phí giao hàng"
          value={order.shipping_fee_vnd !== null ? formatVnd(order.shipping_fee_vnd) : "Chưa rõ"}
        />
        {order.verified_discount_vnd > 0 ? (
          <Row
            label="Giảm giá đã xác minh"
            value={`− ${formatVnd(order.verified_discount_vnd)}`}
            accent="emerald"
          />
        ) : null}
        {order.momo_voucher_vnd > 0 ? (
          <Row
            label="Ưu đãi MoMo"
            value={`− ${formatVnd(order.momo_voucher_vnd)}`}
            accent="pink"
          />
        ) : null}
        <Row
          label="Tổng tiền đến tay"
          value={order.total_vnd !== null ? formatVnd(order.total_vnd) : "Chưa rõ"}
          strong
        />
        <Row label="Ngày giao dự kiến" value={formatEtaRange(order.eta_from, order.eta_to)} />
        <Row
          label="Đổi trả"
          value={order.return_days !== null ? `${order.return_days} ngày` : "Chưa rõ"}
        />
      </dl>

      {data.checks.length > 0 ? (
        <ul className="space-y-1.5 border-t border-slate-200 pt-3">
          {data.checks.map((c) => (
            <CheckLine key={`${c.name}-${c.reason}`} check={c} />
          ))}
        </ul>
      ) : null}

      {/* Luôn hiển thị note của backend cho mọi trường hợp (can_pay, woocommerce, no_longer_fits, unavailable, thiếu ship) */}
      {data.note ? (
        <div
          role="note"
          className={`rounded-xl border px-3.5 py-2.5 text-sm leading-snug ${
            data.can_pay
              ? "border-pink-200 bg-pink-50/70 text-slate-800"
              : hasFailedCheck
                ? "border-rose-300 bg-rose-50 font-medium text-rose-950"
                : "border-amber-300 bg-amber-50 font-medium text-amber-950"
          }`}
        >
          {data.can_pay ? (
            <p className="text-xs font-extrabold uppercase tracking-wide text-pink-700">
              Mô phỏng — không trừ tiền
            </p>
          ) : null}
          <p className={data.can_pay ? "mt-0.5" : ""}>{data.note}</p>
        </div>
      ) : null}

      {data.can_pay ? (
        <button
          type="button"
          onClick={() => setStage("confirmed")}
          className="min-h-[48px] w-full rounded-xl bg-pink-600 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-pink-700 active:bg-pink-800"
        >
          Thanh toán bằng MoMo (mô phỏng)
        </button>
      ) : data.recheck_status === "unavailable" ? (
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={() => void handlePrepare()}
            className="min-h-[48px] w-full rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900"
          >
            Thử kiểm tra &amp; chuẩn bị lại
          </button>
          <OpenLink url={order.open_url} label="Mở trang shop" />
        </div>
      ) : hasFailedCheck ? (
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={onDone}
            className="min-h-[48px] w-full rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800"
          >
            Quay lại chọn mẫu khác
          </button>
          <OpenLink url={order.open_url} label="Xem trực tiếp tại shop" />
        </div>
      ) : (
        <OpenLink
          url={order.open_url}
          label={isRealProduct ? "Mở trang shop để xác nhận phí ship" : "Mở trang shop"}
          primary
        />
      )}
    </div>
  );
}
