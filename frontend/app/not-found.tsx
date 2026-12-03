import Link from "next/link";
import { SaleMascot } from "@/components/SaleMascot";

export default function NotFoundPage() {
  return (
    <div className="pb-safe pt-2">
      <section className="card-pop flex flex-col items-center rounded-2xl border border-teal-100 bg-white px-5 py-8 text-center shadow-sm">
      <div className="flex h-24 w-24 items-center justify-center rounded-full bg-teal-50 ring-1 ring-teal-100">
        <SaleMascot mood="oops" size="lg" />
      </div>

      <span className="mt-4 inline-flex items-center rounded-full bg-teal-50 px-3 py-1 text-xs font-bold tracking-wide text-teal-800 ring-1 ring-inset ring-teal-200/80">
        404 · Không tìm thấy
      </span>

      <h1 className="mt-3 text-xl font-extrabold leading-snug text-slate-900">
        Không tìm thấy trang này
      </h1>
      <p className="mt-2 max-w-xs text-sm leading-relaxed text-slate-600">
        Đường dẫn bạn mở không tồn tại hoặc đã thay đổi trên SaleAI.
      </p>

      <div className="mt-6 w-full">
        <Link
          href="/"
          className="inline-flex min-h-[48px] w-full items-center justify-center gap-2 rounded-xl bg-teal-700 px-5 py-3 text-[15px] font-bold text-white shadow-sm transition hover:bg-teal-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 active:bg-teal-900"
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
      </section>
    </div>
  );
}
