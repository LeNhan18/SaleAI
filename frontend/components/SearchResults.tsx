"use client";

import type { RankedOffer, RelaxSuggestion } from "@/lib/api";
import { OfferCard } from "./OfferCard";

export type SearchResultsProps = {
  results: RankedOffer[];
  relaxSuggestions: RelaxSuggestion[];
  isBusy: boolean;
  onSelectOffer?: (ranked: RankedOffer) => void;
  onApplyRelax: (suggestion: RelaxSuggestion) => void;
};

export function SearchResults({
  results,
  relaxSuggestions,
  isBusy,
  onSelectOffer,
  onApplyRelax,
}: SearchResultsProps) {
  return (
    <section aria-label="Kết quả kiểm chứng" className="space-y-3">
      <div className="flex items-baseline justify-between gap-2 px-1">
        <h2 className="text-base font-extrabold text-slate-900">
          {results.length > 0
            ? `Có ${results.length} mẫu đạt đủ điều kiện`
            : "Chưa có mẫu nào đạt đủ điều kiện"}
        </h2>
        {results.length > 0 ? (
          <span className="text-xs font-medium text-slate-500">Chạm thẻ để kiểm tra lại</span>
        ) : null}
      </div>

      {results.length > 0 ? (
        <div className="space-y-3">
          {results.map((ranked) => (
            <OfferCard
              key={ranked.offer.offer_id}
              ranked={ranked}
              onSelect={onSelectOffer}
            />
          ))}
        </div>
      ) : (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 text-sm text-slate-600 shadow-sm">
          Không có mẫu nào qua đủ các điều kiện hiện tại. Bạn có thể nới nhẹ điều kiện bên dưới hoặc
          chạm vào chip ở trên để điều chỉnh.
        </div>
      )}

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
