"use client";

import { useState } from "react";
import type { RankedOffer, RelaxSuggestion } from "@/lib/api";
import { CompareDrawer } from "./CompareDrawer";
import { OfferCard } from "./OfferCard";
import { SaleMascot } from "./SaleMascot";

export type SearchResultsProps = {
  results: RankedOffer[];
  relaxSuggestions: RelaxSuggestion[];
  isBusy: boolean;
  rejectedCount?: number;
  speech?: { enabled: boolean; onToggle: () => void };
  onSelectOffer?: (ranked: RankedOffer) => void;
  onApplyRelax: (suggestion: RelaxSuggestion) => void;
};

const MAX_COMPARE = 3;

function TrustCompareBlock() {
  const [open, setOpen] = useState(false);

  return (
    <div className="rounded-2xl border border-teal-200 bg-teal-50/70 p-3.5">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex min-h-[44px] w-full items-center justify-between gap-2 text-left"
      >
        <span className="text-xs font-bold uppercase tracking-wide text-teal-800">
          Vì sao SaleAI khác chatbot mua sắm thường?
        </span>
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className={`h-4 w-4 shrink-0 text-teal-700 transition ${open ? "rotate-180" : ""}`}
        >
          <path
            fillRule="evenodd"
            d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {open ? (
        <div className="mt-2.5 space-y-2 text-sm">
          <p className="text-[11px] font-medium text-teal-700">
            Ví dụ minh họa (không phải số liệu của mẫu đang xem):
          </p>
          <div className="flex items-start gap-2 text-slate-500">
            <span aria-hidden="true" className="mt-0.5 shrink-0 font-bold text-slate-400">
              ✗
            </span>
            <p className="leading-snug line-through">
              Chatbot thường: &ldquo;Áo này vừa bạn, size M nhé&rdquo; — đoán size, không xem bảng
              size shop.
            </p>
          </div>
          <div className="flex items-start gap-2 text-teal-900">
            <span aria-hidden="true" className="mt-0.5 shrink-0 font-bold text-teal-700">
              ✓
            </span>
            <p className="leading-snug font-medium">
              SaleAI: so ngực áo bạn cần với đúng bảng size của shop này, có bằng chứng
              (&ldquo;Vì sao?&rdquo;) cho mỗi mẫu.
            </p>
          </div>
          <div className="flex items-start gap-2 text-slate-500">
            <span aria-hidden="true" className="mt-0.5 shrink-0 font-bold text-slate-400">
              ✗
            </span>
            <p className="leading-snug line-through">
              Chatbot thường: báo giá sản phẩm, quên tính thêm ship vào tổng tiền.
            </p>
          </div>
          <div className="flex items-start gap-2 text-teal-900">
            <span aria-hidden="true" className="mt-0.5 shrink-0 font-bold text-teal-700">
              ✓
            </span>
            <p className="leading-snug font-medium">
              SaleAI: hiện tổng đến tay khi có phí ship và báo rõ khi cần kiểm tra tại shop.
            </p>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function SearchResults({
  results,
  relaxSuggestions,
  isBusy,
  rejectedCount = 0,
  speech,
  onSelectOffer,
  onApplyRelax,
}: SearchResultsProps) {
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);

  const canCompare = results.length >= 2;
  const comparedOffers = canCompare
    ? results.filter((item) => selectedIds.includes(item.offer.offer_id))
    : [];
  const showDrawer = compareOpen && comparedOffers.length >= 2;

  function handleToggleCompare(ranked: RankedOffer) {
    const id = ranked.offer.offer_id;
    setSelectedIds((prev) => {
      const activePrev = prev.filter((existing) =>
        results.some((r) => r.offer.offer_id === existing),
      );
      if (activePrev.includes(id)) {
        return activePrev.filter((existing) => existing !== id);
      }
      if (activePrev.length >= MAX_COMPARE) {
        return activePrev;
      }
      return [...activePrev, id];
    });
  }

  function handleRemoveFromCompare(offerId: string) {
    setSelectedIds((prev) => prev.filter((id) => id !== offerId));
  }

  function handleClearCompare() {
    setSelectedIds([]);
    setCompareOpen(false);
  }

  return (
    <section aria-label="Kết quả kiểm chứng" className="space-y-3">
      {results.length > 0 ? <TrustCompareBlock /> : null}

      <div className="flex items-center justify-between gap-2 px-1">
        <div className="flex items-center gap-2">
          <SaleMascot mood={results.length > 0 ? "celebrate" : "oops"} size="xs" />
          <h2 className="text-base font-extrabold text-slate-900">
            {results.length > 0
              ? results.every((result) => result.all_pass)
                ? `Có ${results.length} mẫu đạt đủ điều kiện`
                : `Có ${results.length} mẫu để xem và đối chiếu`
              : "Chưa có mẫu nào đạt đủ điều kiện"}
          </h2>
        </div>
        {results.length > 0 ? (
          <span className="text-xs font-medium text-slate-500">Chạm thẻ để kiểm tra lại</span>
        ) : null}
      </div>

      {results.length > 0 && speech ? (
        <button
          type="button"
          onClick={speech.onToggle}
          aria-pressed={speech.enabled}
          className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border px-3.5 text-sm font-semibold transition ${
            speech.enabled
              ? "border-teal-600 bg-teal-50 text-teal-900"
              : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
          }`}
        >
          <span aria-hidden="true">{speech.enabled ? "🔊" : "🔈"}</span>
          <span>{speech.enabled ? "Tắt đọc to" : "Đọc to kết quả"}</span>
        </button>
      ) : null}

      {rejectedCount > 0 ? (
        <p className="px-1 text-xs font-bold text-teal-800">
          Đã loại {rejectedCount} lựa chọn chưa đạt điều kiện
        </p>
      ) : null}

      {results.length > 0 ? (
        <div className="space-y-3">
          {results.map((ranked) => {
            const isCompared = comparedOffers.some(
              (item) => item.offer.offer_id === ranked.offer.offer_id,
            );
            const compareDisabled = !isCompared && comparedOffers.length >= MAX_COMPARE;

            return (
              <div key={ranked.offer.offer_id} className="card-pop">
                <OfferCard
                  ranked={ranked}
                  onSelect={onSelectOffer}
                  isCompared={isCompared}
                  compareDisabled={compareDisabled}
                  onToggleCompare={canCompare ? handleToggleCompare : undefined}
                />
              </div>
            );
          })}
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-600 shadow-sm">
          Không có mẫu nào qua đủ các điều kiện hiện tại. Bạn có thể nới nhẹ điều kiện bên dưới hoặc
          chạm vào chip ở trên để điều chỉnh.
        </div>
      )}

      {/* Thanh so sánh nổi gọn khi đã chọn ít nhất 1 mẫu */}
      {comparedOffers.length > 0 ? (
        <div
          role="region"
          aria-label="Thanh so sánh sản phẩm"
          className="sticky bottom-3 z-30 flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-teal-300 bg-white/95 px-3.5 py-2.5 shadow-lg backdrop-blur"
        >
          <div className="min-w-0 flex-1">
            <p className="text-sm font-extrabold text-slate-900">
              Đã chọn {comparedOffers.length}/{MAX_COMPARE} mẫu
            </p>
            <p className="text-xs text-slate-500">
              {comparedOffers.length < 2
                ? "Chọn thêm 1–2 mẫu nữa để so sánh song song"
                : "Sẵn sàng so sánh tổng tiền, size và hạn giao"}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleClearCompare}
              className="inline-flex min-h-[44px] items-center rounded-xl border border-slate-300 bg-white px-3 text-xs font-bold text-slate-700 hover:bg-slate-50"
            >
              Bỏ chọn
            </button>
            <button
              type="button"
              disabled={comparedOffers.length < 2}
              onClick={() => setCompareOpen(true)}
              className="inline-flex min-h-[44px] items-center rounded-xl bg-teal-700 px-3.5 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-45"
            >
              So sánh ({comparedOffers.length})
            </button>
          </div>
        </div>
      ) : null}

      {/* Bảng so sánh song song 2-3 mẫu */}
      {showDrawer ? (
        <CompareDrawer
          offers={comparedOffers}
          onClose={() => setCompareOpen(false)}
          onRemove={handleRemoveFromCompare}
          onSelectOffer={
            onSelectOffer
              ? (ranked) => {
                  setCompareOpen(false);
                  onSelectOffer(ranked);
                }
              : undefined
          }
        />
      ) : null}

      {/* Gợi ý nới điều kiện khi kết quả ít (< 3) */}
      {relaxSuggestions.length > 0 ? (
        <div className="rounded-2xl border border-teal-200 bg-teal-50/60 p-3.5">
          <p className="text-xs font-bold uppercase tracking-wide text-teal-800">
            Muốn xem thêm lựa chọn?
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {relaxSuggestions.map((s) => (
              <button
                key={`${s.field}-${String(s.new_value)}`}
                type="button"
                disabled={isBusy}
                onClick={() => onApplyRelax(s)}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-teal-300 bg-white px-3.5 py-2 text-sm font-bold text-teal-800 shadow-sm transition hover:bg-teal-100 active:bg-teal-200 disabled:opacity-50"
              >
                <span>
                  {s.label} (+{s.extra_results} mẫu)
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
