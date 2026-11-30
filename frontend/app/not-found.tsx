import Link from "next/link";

export default function NotFoundPage() {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
      <h1 className="text-lg font-extrabold text-slate-900">Không tìm thấy trang này</h1>
      <p className="mt-2 text-sm text-slate-600">
        Đường dẫn bạn mở không tồn tại trên SaleAI.
      </p>
      <Link
        href="/"
        className="mt-4 inline-flex min-h-[44px] items-center justify-center rounded-xl bg-teal-700 px-5 py-2.5 text-sm font-bold text-white hover:bg-teal-800"
      >
        Về trang chính
      </Link>
    </section>
  );
}
