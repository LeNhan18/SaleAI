"use client";

import { useState } from "react";
import { formatVnd, type CheckName, type RankedOffer } from "@/lib/api";
import { ProductVisual } from "./ProductVisual";

export type RejectedOffersProps = {
  rejected: RankedOffer[];
};

type RejectCategory = "budget" | "stock" | "delivery" | "size" | "other";

type CategoryMeta = {
  label: string;
  pillCls: string;
  badgeCls: string;
  rowCls: string;
};

const CATEGORY_ORDER: RejectCategory[] = ["budget", "stock", "delivery", "size", "other"];

const CATEGORY_META: Record<RejectCategory, CategoryMeta> = {
  budget: {
    label: "Ngân sách",
    pillCls: "bg-rose-50 text-rose-800 ring-rose-200",
    badgeCls: "bg-rose-100 text-rose-900",
    rowCls: "border-rose-200 bg-rose-50 text-rose-950",
  },
  stock: {
    label: "Tồn kho",
    pillCls: "bg-orange-50 text-orange-900 ring-orange-200",
    badgeCls: "bg-orange-100 text-orange-950",
    rowCls: "border-orange-200 bg-orange-50 text-orange-950",
  },
  delivery: {
    label: "Hạn giao",
    pillCls: "bg-amber-50 text-amber-900 ring-amber-300",
    badgeCls: "bg-amber-100 text-amber-950",
    rowCls: "border-amber-200 bg-amber-50 text-amber-950",
  },
  size: {
    label: "Size",
    pillCls: "bg-indigo-50 text-indigo-900 ring-indigo-200",
    badgeCls: "bg-indigo-100 text-indigo-950",
    rowCls: "border-indigo-200 bg-indigo-50 text-indigo-950",
  },
  other: {
    label: "Điều kiện khác",
    pillCls: "bg-slate-100 text-slate-800 ring-slate-200",
    badgeCls: "bg-slate-200 text-slate-900",
    rowCls: "border-slate-200 bg-slate-50 text-slate-900",
  },
};

function toRejectCategory(name: CheckName): RejectCategory {
  if (name === "budget" || name === "stock" || name === "delivery" || name === "size") {
    return name;
  }
  return "other";
}

function getOfferFailCategories(ranked: RankedOffer): RejectCategory[] {
  const seen = new Set<RejectCategory>();
  for (const check of ranked.checks) {
    if (check.status === "fail") {
      seen.add(toRejectCategory(check.name));
    }
  }
  return Array.from(seen);
}

export function RejectedOffers({ rejected }: RejectedOffersProps) {
  const [open, setOpen] = useState(false);
  const [activeFilter, setActiveFilter] = useState<RejectCategory | "all">("all");

  if (rejected.length === 0) return null;

  // Đếm số mẫu bị loại theo từng nhóm lý do backend trả về
  const counts: Record<RejectCategory, number> = {
    budget: 0,
    stock: 0,
    delivery: 0,
    size: 0,
    other: 0,
  };
  for (const item of rejected) {
    for (const cat of getOfferFailCategories(item)) {
      counts[cat] += 1;
    }
  }

  const presentCategories = CATEGORY_ORDER.filter((cat) => counts[cat] > 0);
  const effectiveFilter =
    activeFilter === "all" || counts[activeFilter] > 0 ? activeFilter : "all";
  const visibleOffers =
    effectiveFilter === "all"
      ? rejected
      : rejected.filter((item) => getOfferFailCategories(item).includes(effectiveFilter));

  return (
    <section aria-label="Các mẫu bị loại" className="space-y-3">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex min-h-[52px] w-full items-center justify-between gap-3 rounded-2xl border border-slate-300 bg-white px-4 py-3 text-left shadow-sm transition hover:bg-slate-50 active:bg-slate-100"
      >
        <div className="min-w-0 flex-1">
          <span className="block text-sm font-bold text-slate-800">
            {open ? `Ẩn ${rejected.length} mẫu bị loại` : `Xem ${rejected.length} mẫu bị loại`}
          </span>
          {presentCategories.length > 0 ? (
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {presentCategories.map((cat) => {
                const meta = CATEGORY_META[cat];
                return (
                  <span
                    key={cat}
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-bold ring-1 ring-inset ${meta.pillCls}`}
                  >
                    {meta.label}: {counts[cat]}
                  </span>
                );
              })}
            </div>
          ) : null}
        </div>
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className={`h-5 w-5 shrink-0 text-slate-500 transition ${open ? "rotate-180" : ""}`}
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
          {/* Bộ lọc nhanh theo nhóm lý do loại (chỉ hiện khi có từ 2 nhóm trở lên) */}
          {presentCategories.length >= 2 ? (
            <div
              role="group"
              aria-label="Lọc mẫu bị loại theo lý do"
              className="flex flex-wrap gap-1.5"
            >
              <button
                type="button"
                onClick={() => setActiveFilter("all")}
                aria-pressed={effectiveFilter === "all"}
                className={`inline-flex min-h-[44px] items-center rounded-xl border px-3 text-xs font-bold transition ${
                  effectiveFilter === "all"
                    ? "border-slate-800 bg-slate-800 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                Tất cả ({rejected.length})
              </button>
              {presentCategories.map((cat) => {
                const meta = CATEGORY_META[cat];
                const selected = effectiveFilter === cat;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setActiveFilter(cat)}
                    aria-pressed={selected}
                    className={`inline-flex min-h-[44px] items-center rounded-xl border px-3 text-xs font-bold transition ${
                      selected
                        ? "border-slate-800 bg-slate-800 text-white"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                    }`}
                  >
                    {meta.label} ({counts[cat]})
                  </button>
                );
              })}
            </div>
          ) : null}

          {visibleOffers.map((ranked) => {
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
                    <div className="text-[11px] text-slate-500">
                      {total_vnd !== null ? "Tổng cả ship" : "Giá sản phẩm"}
                    </div>
                    {recommended_size ? (
                      <div className="text-xs font-medium text-slate-600">
                        Size {recommended_size}
                      </div>
                    ) : null}
                  </div>
                </div>

                {/* Lý do bị loại nổi bật phân theo nhóm ngân sách / tồn kho / hạn giao / size */}
                <div className="mt-3 space-y-1.5">
                  {failedChecks.map((chk) => {
                    const cat = toRejectCategory(chk.name);
                    const meta = CATEGORY_META[cat];
                    return (
                      <div
                        key={`${chk.name}-${chk.reason}`}
                        className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-sm font-semibold ${meta.rowCls}`}
                      >
                        <span
                          aria-hidden="true"
                          className={`mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${meta.badgeCls}`}
                        >
                          ✗
                        </span>
                        <div className="min-w-0 flex-1 leading-snug">
                          <span
                            className={`mr-1.5 inline-block rounded-md px-1.5 py-0.5 text-[11px] font-extrabold uppercase tracking-wide ${meta.badgeCls}`}
                          >
                            {meta.label}
                          </span>
                          <span>{chk.message}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </article>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
