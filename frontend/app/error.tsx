"use client";

import { ErrorState } from "@/components/ErrorState";

export default function AppError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="py-4">
      <ErrorState
        title="Đã có sự cố bất ngờ"
        message="Trang gặp lỗi tạm thời. Bạn bấm thử lại để tiếp tục nhé."
        onRetry={reset}
        retryLabel="Tải lại trang"
      />
    </div>
  );
}
