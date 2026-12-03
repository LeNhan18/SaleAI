"use client";

import { SaleMascot } from "./SaleMascot";

export type LoadingStateProps = {
  title?: string;
  hint?: string;
};

export function LoadingState({
  title = "Đang xử lý, bạn đợi chút nhé...",
  hint,
}: LoadingStateProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="card-pop flex flex-col items-center justify-center rounded-2xl border border-teal-200/80 bg-white px-4 py-6 text-center shadow-sm sm:px-5 sm:py-7"
    >
      <div className="relative flex h-20 w-20 items-center justify-center">
        <span
          aria-hidden="true"
          className="absolute inset-0 rounded-full border-4 border-teal-100"
        />
        <span
          aria-hidden="true"
          className="absolute inset-0 animate-spin rounded-full border-4 border-transparent border-t-teal-600 border-r-teal-400 motion-reduce:animate-none"
        />
        <SaleMascot mood="thinking" size="md" />
      </div>

      <p className="mt-4 text-base font-semibold leading-snug text-slate-900">{title}</p>
      {hint ? (
        <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-slate-600">{hint}</p>
      ) : null}

      {/* Khung xương shimmer nhẹ mô phỏng thẻ sản phẩm đang tải */}
      <div
        aria-hidden="true"
        className="mt-5 w-full space-y-2.5 border-t border-teal-100/80 pt-4 text-left"
      >
        <div className="rounded-xl border border-teal-100/70 bg-teal-50/25 p-3">
          <div className="flex items-center gap-3">
            <div className="skeleton-shimmer h-14 w-14 shrink-0 rounded-xl" />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="skeleton-shimmer h-3.5 w-4/5 rounded-full" />
              <div className="skeleton-shimmer h-3 w-3/5 rounded-full" />
              <div className="flex items-center gap-1.5 pt-0.5">
                <div className="skeleton-shimmer h-5 w-16 rounded-full" />
                <div className="skeleton-shimmer h-5 w-20 rounded-full" />
              </div>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-teal-100/50 bg-slate-50/70 p-3 opacity-80">
          <div className="flex items-center gap-3">
            <div className="skeleton-shimmer h-11 w-11 shrink-0 rounded-xl" />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="skeleton-shimmer h-3 w-3/4 rounded-full" />
              <div className="skeleton-shimmer h-2.5 w-1/2 rounded-full" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
