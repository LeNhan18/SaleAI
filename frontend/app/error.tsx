"use client";

import Link from "next/link";
import { ErrorState } from "@/components/ErrorState";

export default function AppError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="pb-safe space-y-3 pt-4">
      <ErrorState
        title="Đã có sự cố bất ngờ"
        message="Trang gặp lỗi tạm thời. Bạn bấm thử lại để tiếp tục nhé."
        hint="Nếu thử lại vẫn chưa được, bạn có thể quay về trang chính để bắt đầu tìm kiếm mới."
        onRetry={reset}
        retryLabel="Tải lại trang"
      />
      <Link
        href="/"
        className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl border border-teal-200 bg-white px-5 py-3 text-[15px] font-semibold text-teal-800 shadow-sm transition hover:bg-teal-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 active:bg-teal-100"
      >
        <svg
          aria-hidden="true"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-4 w-4 shrink-0"
        >
          <path d="M3 10.5L12 3l9 7.5" />
          <path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5" />
        </svg>
        <span>Về trang chính</span>
      </Link>
    </div>
  );
}
