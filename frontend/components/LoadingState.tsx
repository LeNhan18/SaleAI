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
      className="card-pop flex flex-col items-center justify-center rounded-2xl border border-teal-200/80 bg-white px-5 py-8 text-center shadow-sm"
    >
      <div className="relative flex h-20 w-20 items-center justify-center">
        <span
          aria-hidden="true"
          className="absolute inset-0 rounded-full border-4 border-teal-100"
        />
        <span
          aria-hidden="true"
          className="absolute inset-0 animate-spin rounded-full border-4 border-transparent border-t-teal-600 border-r-teal-400"
        />
        <SaleMascot mood="thinking" size="md" />
      </div>

      <p className="mt-4 text-base font-semibold leading-relaxed text-slate-900">{title}</p>
      {hint ? (
        <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-slate-600">{hint}</p>
      ) : null}
    </div>
  );
}
