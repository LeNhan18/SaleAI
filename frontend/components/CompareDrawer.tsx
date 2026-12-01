"use client";

import { useEffect } from "react";
import { formatVnd, type RankedOffer } from "@/lib/api";
import { formatEtaRange, getUnverifiedLabel } from "@/lib/labels";
import { ProductVisual } from "./ProductVisual";

export type CompareDrawerProps = {
  offers: RankedOffer[];
  onClose: () => void;
  onRemove?: (offerId: string) => void;
  onSelectOffer?: (ranked: RankedOffer) => void;
};

export function CompareDrawer({
  offers,
  onClose,
  onRemove,
  onSelectOffer,
}: CompareDrawerProps) {
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  if (offers.length === 0) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="compare-drawer-title"
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-900/50 backdrop-blur-[1px] sm:items-center sm:p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden rounded-t-3xl bg-white shadow-xl sm:rounded-3xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Đầu bảng so sánh */}
        <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3.5">
          <div className="min-w-0 flex-1">
            <h2 id="compare-drawer-title" className="text-base font-extrabold text-slate-900">
              So sánh nhanh ({offers.length} mẫu)
            </h2>
            <p className="text-xs text-slate-500">
              {offers.length >= 3
                ? "Vuốt ngang để đối chiếu đủ 3 mẫu · dữ liệu đã kiểm chứng"
                : "Đối chiếu trực tiếp dữ liệu đã kiểm chứng từ shop"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng bảng so sánh"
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

        {/* Nội dung bảng so sánh song song */}
        <div className="flex-1 overflow-auto px-3 py-3">
          <div className="overflow-x-auto rounded-2xl border border-slate-200">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/90 align-top">
                  <th
                    scope="col"
                    className="sticky left-0 z-10 w-[92px] min-w-[92px] border-r border-slate-200 bg-slate-50 px-2.5 py-3 text-[11px] font-bold uppercase tracking-wide text-slate-500"
                  >
                    Tiêu chí
                  </th>
                  {offers.map((ranked) => {
                    const { offer } = ranked;
                    return (
                      <th
                        key={offer.offer_id}
                        scope="col"
                        className="min-w-[132px] border-r border-slate-200 px-2.5 py-3 font-normal last:border-r-0"
                      >
                        <div className="flex flex-col gap-2">
                          <div className="flex items-start justify-between gap-1.5">
                            <ProductVisual offer={offer} compact />
                            {onRemove && offers.length > 2 ? (
                              <button
                                type="button"
                                onClick={() => onRemove(offer.offer_id)}
                                aria-label={`Bỏ ${offer.title} khỏi so sánh`}
                                className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl text-slate-400 hover:bg-slate-200/70 hover:text-slate-700"
                              >
                                ✕
                              </button>
                            ) : null}
                          </div>
                          <div>
                            <p className="line-clamp-2 text-xs font-extrabold leading-snug text-slate-900">
                              {offer.title}
                            </p>
                            <p className="mt-0.5 truncate text-[11px] text-slate-500">
                              {offer.shop_name}
                            </p>
                            <span className="mt-1 inline-block rounded bg-slate-200/70 px-1.5 py-0.5 text-[11px] font-medium text-slate-700">
                              {offer.color_label}
                            </span>
                          </div>
                        </div>
                      </th>
                    );
                  })}
                </tr>
              </thead>

              <tbody className="divide-y divide-slate-200 bg-white">
                {/* 1. Tổng tiền đến tay */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Tổng đến tay
                  </th>
                  {offers.map(({ offer, total_vnd }) => {
                    const realProduct = offer.source === "woocommerce";
                    return (
                      <td
                        key={offer.offer_id}
                        className="border-r border-slate-200 px-2.5 py-2.5 align-top last:border-r-0"
                      >
                        <div className="text-sm font-extrabold text-teal-700">
                          {total_vnd !== null
                            ? formatVnd(total_vnd)
                            : realProduct
                              ? formatVnd(offer.price_vnd)
                              : "Chưa rõ"}
                        </div>
                        <div className="mt-0.5 text-[11px] leading-snug text-slate-500">
                          {offer.shipping_fee_vnd !== null
                            ? `Giá ${formatVnd(offer.price_vnd)} + ship ${formatVnd(offer.shipping_fee_vnd)}`
                            : `Giá ${formatVnd(offer.price_vnd)} · ship chưa rõ`}
                        </div>
                        {offer.verified_discount_vnd > 0 ? (
                          <div className="mt-0.5 text-[11px] font-medium text-emerald-700">
                            Đã trừ {formatVnd(offer.verified_discount_vnd)}
                          </div>
                        ) : null}
                      </td>
                    );
                  })}
                </tr>

                {/* 2. Ưu đãi MoMo */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Ưu đãi MoMo
                  </th>
                  {offers.map(({ offer }) => (
                    <td
                      key={offer.offer_id}
                      className="border-r border-slate-200 px-2.5 py-2.5 align-top last:border-r-0"
                    >
                      {offer.momo_voucher_vnd > 0 ? (
                        <span className="inline-flex rounded-full bg-pink-50 px-2 py-0.5 text-[11px] font-bold text-pink-700 ring-1 ring-inset ring-pink-200">
                          − {formatVnd(offer.momo_voucher_vnd)}
                        </span>
                      ) : (
                        <span className="text-slate-400">Không có</span>
                      )}
                    </td>
                  ))}
                </tr>

                {/* 3. Size gợi ý */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Size gợi ý
                  </th>
                  {offers.map(({ offer, recommended_size }) => (
                    <td
                      key={offer.offer_id}
                      className="border-r border-slate-200 px-2.5 py-2.5 align-top font-bold text-slate-900 last:border-r-0"
                    >
                      {recommended_size ? (
                        recommended_size
                      ) : offer.variant_size ? (
                        <span>
                          {offer.variant_size}{" "}
                          <span className="font-normal text-slate-500">(biến thể)</span>
                        </span>
                      ) : (
                        <span className="font-normal text-slate-500">Chưa xác định</span>
                      )}
                    </td>
                  ))}
                </tr>

                {/* 4. Ngày giao dự kiến */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Ngày giao
                  </th>
                  {offers.map(({ offer }) => (
                    <td
                      key={offer.offer_id}
                      className="border-r border-slate-200 px-2.5 py-2.5 align-top font-medium text-slate-800 last:border-r-0"
                    >
                      {formatEtaRange(offer.eta_from, offer.eta_to)}
                    </td>
                  ))}
                </tr>

                {/* 5. Đổi trả */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Đổi trả
                  </th>
                  {offers.map(({ offer }) => (
                    <td
                      key={offer.offer_id}
                      className="border-r border-slate-200 px-2.5 py-2.5 align-top text-slate-800 last:border-r-0"
                    >
                      {offer.return_days !== null ? (
                        <span className="font-semibold">{offer.return_days} ngày</span>
                      ) : (
                        <span className="text-slate-500">Chưa rõ</span>
                      )}
                    </td>
                  ))}
                </tr>

                {/* 6. Trạng thái kiểm chứng */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Kiểm chứng
                  </th>
                  {offers.map(({ offer, all_pass, checks }) => {
                    const unverified = checks.filter(
                      (c) => c.status === "unverified" && c.name !== "trust",
                    );
                    return (
                      <td
                        key={offer.offer_id}
                        className="border-r border-slate-200 px-2.5 py-2.5 align-top last:border-r-0"
                      >
                        {all_pass ? (
                          <span className="inline-flex rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-bold text-emerald-800 ring-1 ring-inset ring-emerald-200">
                            ✓ Đạt đủ
                          </span>
                        ) : (
                          <div className="flex flex-wrap gap-1">
                            {unverified.length > 0 ? (
                              unverified.map((chk) => (
                                <span
                                  key={`${chk.name}-${chk.reason}`}
                                  className="inline-flex rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-900 ring-1 ring-inset ring-amber-300"
                                >
                                  ? {getUnverifiedLabel(chk.reason)}
                                </span>
                              ))
                            ) : (
                              <span className="text-amber-900">Có mục cần xem lại</span>
                            )}
                          </div>
                        )}
                      </td>
                    );
                  })}
                </tr>

                {/* 7. Cảnh báo tin cậy (Chống lừa đảo) */}
                <tr>
                  <th
                    scope="row"
                    className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                  >
                    Tin cậy
                  </th>
                  {offers.map(({ offer, checks }) => {
                    const trustCheck = checks.find((c) => c.name === "trust");
                    return (
                      <td
                        key={offer.offer_id}
                        className="border-r border-slate-200 px-2.5 py-2.5 align-top last:border-r-0"
                      >
                        {trustCheck ? (
                          <div className="rounded-lg border border-amber-300 bg-amber-50 p-2 text-amber-950">
                            <span className="block font-extrabold">⚠ Cần cẩn trọng</span>
                            <p className="mt-0.5 leading-snug">{trustCheck.message}</p>
                          </div>
                        ) : (
                          <span className="font-medium text-emerald-800">✓ Bình thường</span>
                        )}
                      </td>
                    );
                  })}
                </tr>

                {/* 8. Chọn mẫu để mở RecheckSheet ngay */}
                {onSelectOffer ? (
                  <tr className="bg-slate-50/70">
                    <th
                      scope="row"
                      className="sticky left-0 z-10 border-r border-slate-200 bg-slate-50 px-2.5 py-2.5 font-bold text-slate-700"
                    >
                      Chọn mua
                    </th>
                    {offers.map((ranked) => (
                      <td
                        key={ranked.offer.offer_id}
                        className="border-r border-slate-200 px-2 py-2.5 align-middle last:border-r-0"
                      >
                        <button
                          type="button"
                          onClick={() => onSelectOffer(ranked)}
                          className="inline-flex min-h-[44px] w-full items-center justify-center rounded-xl bg-teal-700 px-2.5 text-xs font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900"
                        >
                          Kiểm tra &amp; mua
                        </button>
                      </td>
                    ))}
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
        </div>

        {/* Chân bảng */}
        <div className="border-t border-slate-200 bg-white px-4 py-3">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-4 text-sm font-bold text-slate-800 hover:bg-slate-50"
          >
            Đóng so sánh
          </button>
        </div>
      </div>
    </div>
  );
}
