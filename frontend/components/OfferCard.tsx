"use client";

import { useState } from "react";
import { formatVnd, type CheckReason, type CheckResult, type RankedOffer } from "@/lib/api";
import { formatEtaRange, getUnverifiedLabel } from "@/lib/labels";
import { ProductVisual } from "./ProductVisual";

export type OfferCardProps = {
  ranked: RankedOffer;
  onSelect?: (ranked: RankedOffer) => void;
  isCompared?: boolean;
  compareDisabled?: boolean;
  onToggleCompare?: (ranked: RankedOffer) => void;
};

function getTrustReasonTag(reason: CheckReason): string {
  switch (reason) {
    case "price_anomaly":
      return "Giá bất thường";
    case "low_reviews":
      return "Ít đánh giá";
    case "url_mismatch":
      return "Link không khớp shop";
    default:
      return "Dấu hiệu bất thường";
  }
}

function CheckIcon({ status }: { status: CheckResult["status"] }) {
  if (status === "pass") {
    return (
      <span
        aria-label="Đạt"
        className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-xs font-bold text-emerald-800"
      >
        ✓
      </span>
    );
  }
  if (status === "fail") {
    return (
      <span
        aria-label="Không đạt"
        className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-rose-100 text-xs font-bold text-rose-800"
      >
        ✗
      </span>
    );
  }
  return (
    <span
      aria-label="Chưa xác minh"
      className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-900"
    >
      ?
    </span>
  );
}

export function OfferCard({
  ranked,
  onSelect,
  isCompared = false,
  compareDisabled = false,
  onToggleCompare,
}: OfferCardProps) {
  const [showChecks, setShowChecks] = useState(false);
  const { offer, total_vnd, recommended_size, checks, all_pass, reasons, summary } = ranked;

  const unverifiedChecks = checks.filter((c) => c.status === "unverified" && c.name !== "trust");
  const trustCheck = checks.find((c) => c.name === "trust");
  const realProduct = offer.source === "woocommerce";
  const productUrl = realProduct && offer.url.startsWith("https://") ? offer.url : null;
  const hasDualPrimaryActions = Boolean(productUrl && onSelect);

  return (
    <article
      className={`overflow-hidden rounded-2xl border bg-white shadow-sm transition motion-reduce:transition-none ${
        isCompared
          ? "border-teal-500 ring-2 ring-teal-200/80"
          : trustCheck
            ? "border-amber-300 hover:border-amber-400"
            : "border-slate-200/90 hover:border-teal-300"
      }`}
    >
      {/* Ảnh / minh hoạ sản phẩm luôn hiển thị trực quan */}
      {productUrl ? (
        <a
          href={productUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="block"
          aria-label={`Xem ${offer.title} tại ${offer.shop_name}`}
        >
          <ProductVisual
            offer={offer}
            recommendedSize={recommended_size ?? offer.variant_size ?? null}
          />
        </a>
      ) : (
        <button
          type="button"
          onClick={() => onSelect?.(ranked)}
          className="block w-full text-left"
          aria-label={`Kiểm tra lại ${offer.title}`}
        >
          <ProductVisual
            offer={offer}
            recommendedSize={recommended_size ?? offer.variant_size ?? null}
          />
        </button>
      )}

      {/* Vùng chạm chính của thẻ để mở re-check */}
      <div
        role={onSelect ? "button" : undefined}
        tabIndex={onSelect ? 0 : undefined}
        onClick={() => onSelect?.(ranked)}
        onKeyDown={(e) => {
          if (onSelect && (e.key === "Enter" || e.key === " ")) {
            e.preventDefault();
            onSelect(ranked);
          }
        }}
        className={`p-4 ${onSelect ? "cursor-pointer active:bg-slate-50/70" : ""}`}
      >
        {/* Hộp cảnh báo tin cậy (Chống lừa đảo) hiển thị nổi bật ngay đầu thẻ */}
        {trustCheck ? (
          <div
            role="note"
            aria-label="Cảnh báo cần cẩn trọng"
            className="mb-3 rounded-xl border-2 border-amber-400 bg-amber-50 px-3.5 py-2.5 text-amber-950 shadow-sm"
          >
            <div className="flex flex-wrap items-center justify-between gap-1.5">
              <span className="inline-flex items-center gap-1.5 text-sm font-extrabold text-amber-950">
                <span
                  aria-hidden="true"
                  className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-400 text-xs font-black text-amber-950"
                >
                  !
                </span>
                <span>Cần cẩn trọng</span>
              </span>
              <span className="rounded-full bg-amber-200/90 px-2.5 py-0.5 text-[11px] font-bold text-amber-950">
                {getTrustReasonTag(trustCheck.reason)}
              </span>
            </div>
            <p className="mt-1.5 text-sm font-semibold leading-snug text-amber-950">
              {trustCheck.message}
            </p>
            <p className="mt-1 text-xs leading-snug text-amber-900/90">
              SaleAI giữ lại để bạn tự đối chiếu — nên kiểm tra kỹ shop trước khi đặt mua.
            </p>
          </div>
        ) : null}

        {/* Hàng trên: tên sản phẩm + tổng tiền */}
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <h3
              title={offer.title}
              className="line-clamp-2 break-words text-base font-bold leading-snug text-slate-900"
            >
              {offer.title}
            </h3>
            <p className="mt-0.5 truncate text-sm text-slate-600">{offer.shop_name}</p>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
              <span className="max-w-full truncate rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                Màu: {offer.color_label}
              </span>
              {offer.material ? (
                <span className="max-w-full truncate rounded-md bg-slate-100 px-2 py-0.5 text-slate-600">
                  {offer.material}
                </span>
              ) : null}
            </div>
          </div>

          <div className="max-w-[148px] shrink-0 text-right">
            <div className="whitespace-nowrap text-lg font-extrabold tabular-nums text-teal-700">
              {total_vnd !== null
                ? formatVnd(total_vnd)
                : realProduct
                  ? formatVnd(offer.price_vnd)
                  : "Chưa rõ tổng"}
            </div>
            <div className="mt-0.5 text-xs leading-snug tabular-nums text-slate-500">
              {realProduct && total_vnd === null ? (
                "Giá sản phẩm · chưa rõ phí ship"
              ) : offer.shipping_fee_vnd !== null ? (
                <>
                  giá <span className="whitespace-nowrap">{formatVnd(offer.price_vnd)}</span> + ship{" "}
                  <span className="whitespace-nowrap">{formatVnd(offer.shipping_fee_vnd)}</span>
                </>
              ) : (
                <>
                  giá <span className="whitespace-nowrap">{formatVnd(offer.price_vnd)}</span> + ship
                  chưa rõ
                </>
              )}
            </div>
            {offer.verified_discount_vnd > 0 ? (
              <div className="mt-0.5 text-xs font-medium tabular-nums text-emerald-700">
                đã trừ{" "}
                <span className="whitespace-nowrap">
                  {formatVnd(offer.verified_discount_vnd)}
                </span>
              </div>
            ) : null}
            {offer.momo_voucher_vnd > 0 ? (
              <div className="mt-0.5 text-xs font-bold tabular-nums text-pink-700">
                − Voucher MoMo{" "}
                <span className="whitespace-nowrap">{formatVnd(offer.momo_voucher_vnd)}</span>
              </div>
            ) : null}
          </div>
        </div>

        {/* Size gợi ý + ngày giao */}
        <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-slate-50 px-3 py-2 text-sm">
          <div className="min-w-0">
            <span className="block text-xs text-slate-500">
              {recommended_size
                ? "Size gợi ý"
                : offer.variant_size
                  ? "Size của biến thể"
                  : "Size gợi ý"}
            </span>
            <span className="block break-words font-bold text-slate-900">
              {recommended_size ?? offer.variant_size ?? "Chưa xác định"}
            </span>
          </div>
          <div className="min-w-0">
            <span className="block text-xs text-slate-500">Dự kiến nhận</span>
            <span className="block font-semibold tabular-nums text-slate-900">
              {formatEtaRange(offer.eta_from, offer.eta_to)}
            </span>
          </div>
        </div>

        {/* Nhãn trạng thái kiểm chứng (xanh nếu đạt hết, vàng cho unverified) */}
        <div className="mt-3 flex flex-wrap gap-1.5">
          {all_pass ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-800 ring-1 ring-inset ring-emerald-200">
              ✓ Đạt đủ điều kiện
            </span>
          ) : null}

          {unverifiedChecks.map((chk) => (
            <span
              key={`${chk.name}-${chk.reason}`}
              className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-1 text-xs font-bold text-amber-900 ring-1 ring-inset ring-amber-300"
            >
              ? {getUnverifiedLabel(chk.reason)}
            </span>
          ))}
        </div>

        {/* Tóm tắt */}
        {summary ? (
          <p className="mt-2.5 text-sm leading-relaxed text-slate-700">{summary}</p>
        ) : null}

        {/* Reasons dạng tag */}
        {reasons.length > 0 ? (
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {reasons.map((reason, idx) => (
              <span
                key={`${idx}-${reason}`}
                className="rounded-lg bg-teal-50/80 px-2.5 py-1 text-xs font-medium text-teal-900"
              >
                {reason}
              </span>
            ))}
          </div>
        ) : null}
      </div>

      {/* Thanh hành động dưới thẻ: "Vì sao?", "So sánh", mở shop (nếu có), "Kiểm tra & mua" */}
      <div
        className={`border-t border-slate-100 bg-slate-50/60 px-3 py-2.5 ${
          hasDualPrimaryActions || onToggleCompare
            ? "flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"
            : "flex items-center justify-between gap-2"
        }`}
      >
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setShowChecks((prev) => !prev);
            }}
            aria-expanded={showChecks}
            className="inline-flex min-h-[44px] items-center justify-center gap-1.5 whitespace-nowrap rounded-xl px-2.5 text-sm font-semibold text-teal-700 transition hover:bg-teal-50 motion-reduce:transition-none"
          >
            <span>{showChecks ? "Ẩn chi tiết" : "Vì sao?"}</span>
            <svg
              aria-hidden="true"
              viewBox="0 0 20 20"
              fill="currentColor"
              className={`h-4 w-4 transition motion-reduce:transition-none ${showChecks ? "rotate-180" : ""}`}
            >
              <path
                fillRule="evenodd"
                d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
                clipRule="evenodd"
              />
            </svg>
          </button>

          {onToggleCompare ? (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onToggleCompare(ranked);
              }}
              disabled={compareDisabled}
              aria-pressed={isCompared}
              aria-label={
                isCompared
                  ? `Bỏ ${offer.title} khỏi bảng so sánh`
                  : `Chọn ${offer.title} để so sánh`
              }
              className={`inline-flex min-h-[44px] items-center justify-center gap-1 whitespace-nowrap rounded-xl border px-3 text-xs font-bold transition motion-reduce:transition-none disabled:cursor-not-allowed disabled:opacity-45 ${
                isCompared
                  ? "border-teal-600 bg-teal-50 text-teal-900"
                  : "border-slate-300 bg-white text-slate-700 hover:border-teal-400 hover:bg-teal-50/40"
              }`}
            >
              <span aria-hidden="true">{isCompared ? "✓" : "+"}</span>
              <span>{isCompared ? "Đang so sánh" : "So sánh"}</span>
            </button>
          ) : null}
        </div>

        {productUrl || onSelect ? (
          <div
            className={
              hasDualPrimaryActions
                ? "grid w-full grid-cols-2 gap-2 sm:flex sm:w-auto sm:items-center"
                : onToggleCompare
                  ? "flex w-full sm:w-auto"
                  : "flex shrink-0"
            }
          >
            {productUrl ? (
              <a
                href={productUrl}
                target="_blank"
                rel="noopener noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="inline-flex min-h-[44px] w-full items-center justify-center whitespace-nowrap rounded-xl border border-teal-200 bg-white px-3 text-xs font-bold text-teal-800 transition hover:bg-teal-50 motion-reduce:transition-none sm:w-auto sm:text-sm"
              >
                Xem tại shop ↗
              </a>
            ) : null}

            {onSelect ? (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSelect(ranked);
                }}
                className={`inline-flex min-h-[44px] items-center justify-center gap-1 whitespace-nowrap rounded-xl bg-teal-700 px-3.5 text-xs font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 motion-reduce:transition-none sm:text-sm ${
                  hasDualPrimaryActions || onToggleCompare ? "w-full sm:w-auto" : ""
                }`}
              >
                <span>Kiểm tra &amp; mua</span>
              </button>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Danh sách checks khi bấm "Vì sao?" */}
      {showChecks ? (
        <div className="border-t border-slate-200/80 bg-white px-4 py-3">
          <ul className="space-y-2">
            {checks.map((chk) => (
              <li key={`${chk.name}-${chk.reason}`} className="flex items-start gap-2.5 text-sm">
                <CheckIcon status={chk.status} />
                <span className="leading-snug text-slate-800">{chk.message}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </article>
  );
}
