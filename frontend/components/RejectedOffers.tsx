"use client";

import { useState } from "react";
import { formatVnd, type RankedOffer } from "@/lib/api";
import { ProductVisual } from "./ProductVisual";

export type RejectedOffersProps = {
  rejected: RankedOffer[];
};

export function RejectedOffers({ rejected }: RejectedOffersProps) {
  const [open, setOpen] = useState(false);

  if (rejected.length === 0) return null;

  return (
    <section aria-label="Các mẫu bị loại" className="space-y-3">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex min-h-[48px] w-full items-center justify-between rounded-2xl border border-slate-300 bg-white px-4 py-3 text-left text-sm font-bold text-slate-800 shadow-sm transition hover:bg-slate-50 active:bg-slate-100"
      >
        <span>
          {open ? `Ẩn ${rejected.length} mẫu bị loại` : `Xem ${rejected.length} mẫu bị loại`}
        </span>
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className={`h-5 w-5 text-slate-500 transition ${open ? "rotate-180" : ""}`}
        >
          <path
            fillRule="evenodd"
            d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {open ? (
        <div className="space-y-2.5">
          {rejected.map((ranked) => {
            const { offer, total_vnd, recommended_size, checks } = ranked;
            const failedChecks = checks.filter((c) => c.status === "fail");

            return (
              <article
                key={offer.offer_id}
                className="rounded-2xl border border-rose-200 bg-white p-4 shadow-sm"
              >
                <div className="flex items-start gap-3">
                  <ProductVisual offer={offer} compact />
                  <div className="min-w-0 flex-1">
                    <h3 className="text-base font-bold leading-snug text-slate-900">
                      {offer.title}
                    </h3>
                    <p className="mt-0.5 text-sm text-slate-600">
                      {offer.shop_name} · Màu {offer.color_label}
                    </p>
                  </div>

                  <div className="shrink-0 text-right">
                    <div className="text-base font-bold text-slate-700">
                      {total_vnd !== null ? formatVnd(total_vnd) : formatVnd(offer.price_vnd)}
                    </div>
                    {recommended_size ? (
                      <div className="text-xs text-slate-500">Size {recommended_size}</div>
                    ) : null}
                  </div>
                </div>

                {/* Lý do bị loại nổi bật từ check fail */}
                <div className="mt-3 space-y-1.5">
                  {failedChecks.map((chk) => (
                    <div
                      key={`${chk.name}-${chk.reason}`}
                      className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-900"
                    >
                      <span
                        aria-hidden="true"
                        className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-rose-200 text-xs font-bold text-rose-900"
                      >
                        ✗
                      </span>
                      <span className="leading-snug">{chk.message}</span>
                    </div>
                  ))}
                </div>
              </article>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
