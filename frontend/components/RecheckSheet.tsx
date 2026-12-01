"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  formatVnd,
  getAnonId,
  recheck,
  type FieldChange,
  type Profile,
  type RankedOffer,
  type RecheckResponse,
  type ShoppingIntent,
} from "@/lib/api";
import { formatTimeHm } from "@/lib/labels";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";
import { OrderPrepare } from "./OrderPrepare";
import { ProductVisual } from "./ProductVisual";
import { SaleMascot } from "./SaleMascot";

export type RecheckSheetProps = {
  ranked: RankedOffer;
  intent: ShoppingIntent;
  tempProfile: Profile | null;
  onClose: () => void;
};

type RecheckError = {
  status: number | null;
  title: string;
  message: string;
};

const FIELD_LABELS: Record<string, string> = {
  price_vnd: "Giá sản phẩm",
  shipping_fee_vnd: "Phí giao hàng",
  total_vnd: "Tổng tiền cả ship",
  stock: "Tồn kho",
  stock_by_size: "Tồn kho theo size",
  in_stock: "Tình trạng còn hàng",
  eta_from: "Ngày giao sớm nhất",
  eta_to: "Ngày giao muộn nhất",
};

const MONEY_FIELDS = new Set(["price_vnd", "shipping_fee_vnd", "total_vnd"]);

function formatChangeValue(field: string, value: number | string | null): string {
  if (value === null) return "chưa rõ";
  if (typeof value === "number" && MONEY_FIELDS.has(field)) {
    return formatVnd(value);
  }
  return String(value);
}

function formatChangeLine(change: FieldChange): string {
  const label = FIELD_LABELS[change.field] ?? change.field;
  const before = formatChangeValue(change.field, change.before);
  const after = formatChangeValue(change.field, change.after);
  return `${label}: ${before} → ${after}`;
}

function isSafeExternalUrl(url: string): boolean {
  return url.startsWith("https://");
}

function buildRecheckError(err: unknown): RecheckError {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      return {
        status: 429,
        title: "Bạn thao tác hơi nhanh",
        message:
          err.message ||
          "Hệ thống đang giới hạn lượt kiểm tra tạm thời. Bạn đợi vài giây rồi thử lại nhé.",
      };
    }
    if (err.status === 404) {
      return {
        status: 404,
        title: "Không tìm thấy mẫu này",
        message:
          err.message ||
          "Mẫu sản phẩm không còn trên hệ thống. Bạn chọn mẫu khác hoặc xem trực tiếp tại shop nhé.",
      };
    }
    if (err.status === 503) {
      return {
        status: 503,
        title: "Shop tạm thời chưa phản hồi",
        message:
          err.message ||
          "Chưa kiểm tra lại được giá và tồn kho từ shop lúc này. Bạn thử lại hoặc mở trang shop nhé.",
      };
    }
    return {
      status: err.status,
      title: "Chưa kiểm tra lại được lúc này",
      message: err.message || "Không kiểm tra lại được giá và tồn kho lúc này. Bạn thử lại nhé.",
    };
  }
  return {
    status: null,
    title: "Chưa kiểm tra lại được lúc này",
    message: "Không kiểm tra lại được giá và tồn kho lúc này. Bạn thử lại nhé.",
  };
}

export function RecheckSheet({ ranked, intent, tempProfile, onClose }: RecheckSheetProps) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<RecheckError | null>(null);
  const [data, setData] = useState<RecheckResponse | null>(null);

  const runRecheck = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const anonId = getAnonId();
      const res = await recheck(
        ranked.offer.offer_id,
        intent,
        anonId,
        ranked.recommended_size ?? ranked.offer.variant_size ?? null,
        intent.profile_mode === "temp" ? tempProfile : null,
      );
      setData(res);
    } catch (err) {
      setError(buildRecheckError(err));
    } finally {
      setLoading(false);
    }
  }, [ranked.offer.offer_id, ranked.offer.variant_size, ranked.recommended_size, intent, tempProfile]);

  useEffect(() => {
    void runRecheck();
  }, [runRecheck]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  const effectiveResult = data?.result ?? ranked;
  const effectiveOffer = effectiveResult.offer;
  const recSize = effectiveResult.recommended_size ?? effectiveOffer.variant_size;
  const stockCount =
    recSize && effectiveOffer.stock_by_size
      ? effectiveOffer.stock_by_size[recSize]
      : undefined;
  const checkedTime = data ? formatTimeHm(data.checked_at) : "";
  const realProduct = effectiveOffer.source === "woocommerce";
  const openUrl =
    data?.status === "unavailable" && realProduct
      ? ranked.offer.url
      : data?.open_url ?? ranked.offer.url;
  const canOpenSafeUrl = isSafeExternalUrl(openUrl);
  const trustCheck = effectiveResult.checks.find((check) => check.name === "trust");

  const stockCheck = effectiveResult.checks.find((check) => check.name === "stock");
  const sizeStockText =
    stockCheck?.status === "pass"
      ? typeof stockCount === "number" && recSize
        ? `còn ${stockCount} sản phẩm size ${recSize}`
        : stockCheck.message
      : "chưa xác minh tồn kho";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="recheck-sheet-title"
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 backdrop-blur-[1px] sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-t-3xl bg-white p-5 shadow-xl sm:rounded-3xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Thanh kéo trên mobile + hình sản phẩm + nút đóng */}
        <div className="mb-3 flex items-center justify-between gap-3">
          <ProductVisual offer={effectiveOffer} compact />
          <div className="min-w-0 flex-1">
            <h2 id="recheck-sheet-title" className="truncate text-lg font-extrabold text-slate-900">
              {effectiveOffer.title}
            </h2>
            <p className="truncate text-sm text-slate-600">
              {effectiveOffer.shop_name} · Màu {effectiveOffer.color_label}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng bảng kiểm tra lại"
            className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-600 hover:bg-slate-200"
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2.2}
              strokeLinecap="round"
              strokeLinejoin="round"
              className="h-5 w-5"
            >
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>

        {/* Trạng thái đang kiểm tra */}
        {loading ? (
          <LoadingState
            title="Đang kiểm tra lại giá & tồn kho…"
            hint="SaleAI kiểm tra lại với shop trước khi bạn mở trang mua."
          />
        ) : null}

        {/* Lỗi kết nối / máy chủ (404 / 429 / 503) */}
        {!loading && error ? (
          <div className="space-y-3">
            <ErrorState
              title={error.title}
              message={error.message}
              onRetry={() => void runRecheck()}
              onBack={onClose}
              backLabel="Quay lại danh sách"
            />
            {isSafeExternalUrl(ranked.offer.url) ? (
              <a
                href={ranked.offer.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex min-h-[48px] w-full items-center justify-center gap-1.5 rounded-xl border border-teal-300 bg-white px-4 py-3 text-base font-bold text-teal-800 hover:bg-teal-50"
              >
                <span>Mở trang shop</span>
                <span aria-hidden="true">↗</span>
              </a>
            ) : null}
          </div>
        ) : null}

        {/* Kết quả re-check */}
        {!loading && !error && data ? (
          <div className="space-y-4">
            {/* Cảnh báo tin cậy (Chống lừa đảo) không bao giờ bị ẩn sau recheck */}
            {trustCheck ? (
              <div
                role="note"
                aria-label="Cảnh báo cần cẩn trọng"
                className="rounded-2xl border-2 border-amber-400 bg-amber-50 px-3.5 py-3 text-amber-950"
              >
                <p className="text-sm font-extrabold">⚠ Cần cẩn trọng trước khi đặt mua</p>
                <p className="mt-1 text-sm font-semibold leading-snug">{trustCheck.message}</p>
              </div>
            ) : null}

            {/* 1. UNCHANGED */}
            {data.status === "unchanged" ? (
              <div className="card-pop flex items-start gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-950">
                <SaleMascot mood="celebrate" size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="text-base font-bold leading-snug">
                    Giá hiện tại {formatVnd(effectiveOffer.price_vnd)} · {sizeStockText} · kiểm tra
                    lúc {checkedTime}
                  </p>
                  {effectiveResult.total_vnd !== null ? (
                    <p className="mt-1 text-sm text-emerald-900">
                      Tổng đến tay:{" "}
                      <strong>{formatVnd(effectiveResult.total_vnd)}</strong> (đã gồm ship)
                    </p>
                  ) : null}
                </div>
              </div>
            ) : null}

            {/* 2. CHANGED (nhưng vẫn đạt) */}
            {data.status === "changed" ? (
              <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-amber-950">
                <p className="text-base font-bold leading-snug">
                  {effectiveResult.all_pass
                    ? `Có thay đổi lúc ${checkedTime}, các điều kiện vẫn đạt`
                    : `Có thay đổi lúc ${checkedTime}, một số điều kiện chưa xác minh`}
                </p>
                {data.changes.length > 0 ? (
                  <ul className="mt-2 space-y-1 text-sm font-medium">
                    {data.changes.map((c) => (
                      <li key={`${c.field}-${String(c.after)}`}>• {formatChangeLine(c)}</li>
                    ))}
                  </ul>
                ) : null}
                {effectiveResult.total_vnd !== null ? (
                  <p className="mt-2 text-sm">
                    Tổng mới đến tay:{" "}
                    <strong>{formatVnd(effectiveResult.total_vnd)}</strong>
                  </p>
                ) : null}
              </div>
            ) : null}

            {/* 3. NO LONGER FITS */}
            {data.status === "no_longer_fits" ? (
              <div className="card-pop rounded-2xl border border-rose-300 bg-rose-50 p-4 text-rose-950">
                <div className="flex items-start gap-3">
                  <SaleMascot mood="oops" size="sm" />
                  <p className="text-base font-bold leading-snug">
                    Mẫu này không còn đạt điều kiện của bạn (kiểm tra lúc {checkedTime})
                  </p>
                </div>
                {data.changes.length > 0 ? (
                  <ul className="mt-2 space-y-1 text-sm font-medium">
                    {data.changes.map((c) => (
                      <li key={`${c.field}-${String(c.after)}`}>• {formatChangeLine(c)}</li>
                    ))}
                  </ul>
                ) : null}
                {data.result ? (
                  <ul className="mt-2 space-y-1 text-sm">
                    {data.result.checks
                      .filter((c) => c.status === "fail")
                      .map((c) => (
                        <li key={`${c.name}-${c.reason}`} className="font-semibold text-rose-900">
                          ✗ {c.message}
                        </li>
                      ))}
                  </ul>
                ) : null}
                <p className="mt-2 text-sm text-rose-900">
                  Bạn nên quay lại danh sách để chọn mẫu khác phù hợp hơn nhé.
                </p>
              </div>
            ) : null}

            {/* 4. UNAVAILABLE */}
            {data.status === "unavailable" ? (
              <div className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-amber-950">
                <span className="inline-flex items-center rounded-full bg-amber-200/80 px-2.5 py-0.5 text-xs font-bold text-amber-950">
                  ? Chưa xác minh lại
                </span>
                <p className="mt-2 text-sm leading-relaxed">
                  Không kết nối được nguồn shop lúc {checkedTime} để kiểm tra lại giá và tồn kho.
                  Bạn có thể kiểm tra trực tiếp tại shop trước khi thanh toán.
                </p>
              </div>
            ) : null}

            {/* Tóm tắt ngắn */}
            {effectiveResult.summary ? (
              <p className="text-sm leading-relaxed text-slate-600">{effectiveResult.summary}</p>
            ) : null}

            {data.status !== "no_longer_fits" ? (
              <OrderPrepare
                key={data.checked_at}
                offerId={ranked.offer.offer_id}
                size={recSize ?? null}
                intent={intent}
                tempProfile={tempProfile}
                fallbackUrl={canOpenSafeUrl ? openUrl : undefined}
                isRealProduct={realProduct}
                onDone={onClose}
              />
            ) : null}

            {/* Nút hành động */}
            <div className="flex flex-col gap-2.5 pt-1">
              {data.status !== "no_longer_fits" && canOpenSafeUrl ? (
                <a
                  href={openUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl border border-teal-300 bg-white px-4 py-3 text-base font-bold text-teal-800 shadow-sm transition hover:bg-teal-50 active:bg-teal-100"
                >
                  <span>{realProduct ? "Mở trang mua của shop" : "Mở trang shop"}</span>
                  <svg
                    aria-hidden="true"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth={2.2}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="h-4 w-4"
                  >
                    <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
                    <polyline points="15 3 21 3 21 9" />
                    <line x1="10" x2="21" y1="14" y2="3" />
                  </svg>
                </a>
              ) : null}

              <button
                type="button"
                onClick={onClose}
                className={`min-h-[48px] w-full rounded-xl px-4 py-3 text-base font-semibold transition ${
                  data.status === "no_longer_fits"
                    ? "bg-teal-700 font-bold text-white hover:bg-teal-800"
                    : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
                }`}
              >
                Quay lại danh sách
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
