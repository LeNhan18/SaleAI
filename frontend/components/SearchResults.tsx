"use client";

import { useState } from "react";
import type { RankedOffer, RelaxSuggestion } from "@/lib/api";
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
          {results.map((ranked) => (
            <div key={ranked.offer.offer_id} className="card-pop">
              <OfferCard
                ranked={ranked}
                onSelect={onSelectOffer}
              />
            </div>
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
